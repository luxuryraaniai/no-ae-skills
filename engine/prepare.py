"""Clip -> 24 fps frames, person cutout, sound and 3D camera. Results are kept in work/<clip name>/ and reused."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import glob
import os
import shutil
import subprocess as sp
import urllib.request

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "rvm.onnx")
MODEL_URL = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"


def probe(src):
    o = sp.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", src], text=True)
    a, b = o.strip().strip(",").split("/")
    return float(a) / float(b)


def frames(src, d, size):
    w, h = size
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"

    def cut(vf):
        shutil.rmtree(f"{d}/frames", ignore_errors=True)
        os.makedirs(f"{d}/frames")
        sp.check_call(["ffmpeg", "-y", "-v", "error", "-i", src, "-vf", vf + fit, "-fps_mode", "passthrough", "-start_number", "0", "-q:v", "2", f"{d}/frames/%04d.jpg"])
        return sorted(glob.glob(f"{d}/frames/*.jpg"))

    fps = probe(src)
    if abs(fps - 30) < 0.1:                                  # many AI clips are 24 fps stored as 30: every 5th frame is a repeat
        fs = cut("")
        g = [cv2.resize(cv2.imread(f, 0), (160, 160), interpolation=cv2.INTER_AREA).astype(np.int16) for f in fs]
        k = np.array([99.0] + [np.abs(b - a).mean() for a, b in zip(g, g[1:])])
        idx = np.arange(1, len(k)) % 5
        phase = [k[1:][idx == p].mean() if (idx == p).any() else 99 for p in range(5)]
        if min(phase) < 0.25 * np.median(phase):
            keep = []
            for s in range(0, len(fs), 5):
                c = list(range(s, min(s + 5, len(fs))))
                if len(c) == 5:
                    c.remove(min([x for x in c if x > 0], key=lambda x: k[x]))
                keep += c
            for x in set(range(len(fs))) - set(keep):
                os.remove(fs[x])
            for n, x in enumerate(keep):
                os.replace(fs[x], f"{d}/frames/{n:04d}.jpg")
        else:
            cut("fps=24,")
    else:
        cut("" if abs(fps - 24) < 0.1 else "fps=24,")
    fs = sorted(glob.glob(f"{d}/frames/*.jpg"))
    while len(fs) > 24 and cv2.imread(fs[-1], 0)[::16, ::16].std() < 6:      # blank frames some generators add at the end
        os.remove(fs.pop())
    return fs


def matte(fs, d, on=True):
    shutil.rmtree(f"{d}/matte", ignore_errors=True)
    os.makedirs(f"{d}/matte")
    if not on:
        for k, f in enumerate(fs):
            cv2.imwrite(f"{d}/matte/{k:04d}.png", np.zeros(cv2.imread(f).shape[:2], np.uint8))
        return
    if not os.path.exists(MODEL):
        print("  getting the person cutout model (15 MB, one time)")
        urllib.request.urlretrieve(MODEL_URL, MODEL + ".part")
        os.replace(MODEL + ".part", MODEL)
    import onnxruntime as ort
    s = ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
    rec, ratio = [np.zeros((1, 1, 1, 1), np.float32)] * 4, np.array([0.375], np.float32)
    warm = min(12, len(fs) - 1)
    for n, k in enumerate(list(range(warm, 0, -1)) + list(range(len(fs)))):
        x = cv2.imread(fs[k])[..., ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        o = s.run(None, {"src": x, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ratio})
        rec = o[2:]
        if n >= warm:
            cv2.imwrite(f"{d}/matte/{k:04d}.png", (o[1][0, 0] * 255).astype(np.uint8))


def prepare(name, c, size, work="work"):
    """c: {"file": ..., "track": true, "cutout": true}"""
    d = f"{work}/{name}"
    stamp = f"{os.path.abspath(c['file'])} {os.path.getmtime(c['file'])} {size} {c.get('cutout', True)}"
    if os.path.exists(f"{d}/done") and open(f"{d}/done").read() == stamp:
        return d
    print(f"clip {name}: frames, cutout, camera ...", flush=True)
    os.makedirs(d, exist_ok=True)
    fs = frames(c["file"], d, size)
    matte(fs, d, c.get("cutout", True))
    sp.run(["ffmpeg", "-y", "-v", "error", "-i", c["file"], "-vn", "-ac", "2", "-ar", "48000", f"{d}/voice.wav"], stderr=sp.DEVNULL)
    if os.path.exists(f"{d}/camera.npz"):
        os.remove(f"{d}/camera.npz")
    if c.get("track", True):
        from track import track
        track(d)
    open(f"{d}/done", "w").write(stamp)
    print(f"  {len(fs)} frames, {len(fs) / 24:.2f} seconds", flush=True)
    return d
