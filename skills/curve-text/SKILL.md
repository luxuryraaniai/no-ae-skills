---
name: curve-text
description: Makes big curved text that builds up around a talking person, word by word on the voice. Use for curved text, text on a path, arc captions, wavy typography, words around the body.
---

# CURVE: sentences that bend around you

A sentence rides on a curved line around the person. Each word slides in along the line exactly when it is spoken, and the words get bigger towards the end.

## Recipe
- Style `curve`, 4 to 8 words on one line. Longer sentences: two curves.
- `arch` over the head when there is free space above. `wave` from one side to the other. `smile` under the face. `rise` for growing or going up.
- `"grow": [0.7, 1.35]`: small first word, huge last word. The most important word comes last and is the accent.
- `"layer": "weave"` lets the line pass behind the head and in front of the body. For `smile` use `front`.
- Build up: the first curve stays while the second one arrives, then both leave together with the same `end`.
- Keep your own points at least 60 px away from the picture edge, and never put a front curve over the face.
- Colours that work: white plus a warm glowing cream.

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
