"""One-time setup:  python install.py
Checks ffmpeg and gets the free Python packages. Uses pip; where pip does not work (Higgsfield Katana), it unpacks the wheels from PyPI into scripts/.lib"""
import importlib
import io
import json
import os
import platform
import shutil
import subprocess as sp
import sys
import urllib.request
import zipfile

NEED = {"numpy": "numpy", "cv2": "opencv-python-headless", "scipy": "scipy", "fontTools": "fonttools", "pathops": "skia-pathops", "onnxruntime": "onnxruntime", "pocketsphinx": "pocketsphinx"}
LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".lib")


def missing():
    importlib.invalidate_caches()
    out = []
    for mod, pkg in NEED.items():
        try:
            importlib.import_module(mod)
        except Exception:
            out.append(pkg)
    return out


def wheel(pkg):
    files = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json"))["urls"]
    v = f"cp{sys.version_info[0]}{sys.version_info[1]}"
    cpu = platform.machine()

    def score(n):
        if n.endswith("none-any.whl"):
            return 1
        if "manylinux" not in n or cpu not in n:
            return 0
        return 3 if f"{v}-{v}-" in n else 2 if "-abi3-" in n and int(n.split("-cp3")[1].split("-")[0]) <= sys.version_info[1] else 0
    best = max(files, key=lambda f: score(f["filename"]))
    if not score(best["filename"]):
        raise RuntimeError("no ready file for this computer")
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(best["url"]).read())).extractall(LIB)


if __name__ == "__main__":
    sys.path.insert(0, LIB)
    if not shutil.which("ffmpeg"):
        print("! ffmpeg is missing. Mac: brew install ffmpeg   Windows: winget install ffmpeg   Linux: apt install ffmpeg")
    todo = missing()
    if todo:
        print("installing", " ".join(todo))
        for extra in ([], ["--break-system-packages"], ["--user"]):
            if sp.run([sys.executable, "-m", "pip", "install", "-q", *extra, *todo], stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode == 0:
                break
        for pkg in missing():
            try:
                os.makedirs(LIB, exist_ok=True)
                wheel(pkg)
            except Exception as e:
                print(f"  {pkg}: {e}")
        todo = missing()
    optional = "pocketsphinx"                                # only for word timing without faster-whisper
    if [p for p in todo if p != optional]:
        raise SystemExit("still missing: " + " ".join(todo))
    print("ready" + (" (word timing needs faster-whisper here)" if optional in todo else ""))
