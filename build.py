"""Run this after every change:  python build.py [github-name/repo-name]
engine/ + src/ -> skills/ (each skill complete in its own folder) and dist/*.zip (ready to upload to Claude)."""
import json
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
cfg = json.load(open("src/repo.json"))
if len(sys.argv) > 1:
    cfg["repo"] = sys.argv[1]
    json.dump(cfg, open("src/repo.json", "w"), indent=1)
REPO = cfg["repo"]
SKILLS = json.load(open("src/skills.json", encoding="utf-8"))
LINK = f"https://github.com/{REPO}"


def fix(s):
    return s.replace("https://github.com/OWNER/REPO", LINK).replace("OWNER/REPO", REPO)


def write(p, s):
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    open(p, "w", encoding="utf-8").write(s)


shutil.rmtree("skills", ignore_errors=True)
shutil.rmtree("dist", ignore_errors=True)
for name, s in SKILLS.items():
    d = f"skills/{name}"
    shutil.copytree("engine", f"{d}/scripts", ignore=shutil.ignore_patterns("__pycache__", "*.onnx", ".lib", "GUIDE.md"))
    write(f"{d}/GUIDE.md", fix(open("engine/GUIDE.md", encoding="utf-8").read()))
    ex = {"size": [1920, 1080], "transition": "whip", "clips": {"1": "clip1.mp4", "2": "clip2.mp4"}}
    if s.get("loop"):
        ex["loop"] = True
    if s["colors"]:
        ex["colors"] = s["colors"]
    ex["shots"] = s["shots"]
    write(f"{d}/example.json", json.dumps(ex, indent=1, ensure_ascii=False))
    write(f"{d}/SKILL.md", f"""---
name: {name}
description: {s['description']}
---

# {s['title']}

{s['body']}

## Steps
1. Read `GUIDE.md` in this folder. It has the setup for normal Claude and for Higgsfield Katana, and every field of the project file. If the Higgsfield connector is there and the clips are already in it, use Katana. Otherwise work here with the attached clips.
2. Ask only for what is missing: the clips, the script, an optional song and its start second, the comment keyword. Ask in one short message.
3. Install once: `python scripts/install.py`
4. Get the time of every word: `python scripts/words.py clip1.mp4 "script of the clip"`
5. Copy `example.json` to the job folder as `project.json` and fill it with the person's clips, words and times. Keep the recipe above.
6. `python scripts/make.py project.json check`, fix every line with `!`, then `preview` and look at the pictures yourself.
7. `python scripts/make.py project.json render`, then send `final.mp4`.

## Never
- No word on screen before it is spoken, no spoken word missing.
- No text over the face, no text cut at the edge, no two texts on top of each other.
- No paid generation tools.
""")
write("skills/talking-clip-prompts/SKILL.md", open("src/talking-clip-prompts.md", encoding="utf-8").read())
os.makedirs("dist")
for name in sorted(os.listdir("skills")):
    desc = re.search(r"^description: (.+)$", open(f"skills/{name}/SKILL.md", encoding="utf-8").read(), re.M)[1]
    assert len(desc) <= 200, f"{name}: description is {len(desc)} characters, the limit is 200"
    with zipfile.ZipFile(f"dist/{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for r, _, fs in os.walk(f"skills/{name}"):
            for f in sorted(fs):
                z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), "skills"))
write(".claude-plugin/marketplace.json", json.dumps({
    "name": cfg["marketplace"], "description": cfg["about"], "owner": {"name": cfg["owner"]},
    "plugins": [{"name": cfg["marketplace"], "source": "./", "description": cfg["about"]}]}, indent=2, ensure_ascii=False) + "\n")
write("README.md", fix(open("src/README.md", encoding="utf-8").read()).replace("MARKETPLACE", cfg["marketplace"]))
print("built", ", ".join(sorted(os.listdir("skills"))), "for", REPO)
