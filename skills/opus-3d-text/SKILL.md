---
name: opus-3d-text
description: Puts solid 3D sentence blocks into a talking video, tracked to the camera and hidden behind the person. Use for 3D text, words in the room, tracked captions, circular text around the head.
---

# OPUS: 3D words inside your room

The words look like real objects standing in the room. They land one by one on the voice, stay locked while the camera moves, and the person walks in front of them.

## Recipe
- Style `block`. Two or three words per line, two or three lines per block.
- Main block `behind` the person, beside the head and 10 to 20 percent hidden by hair or shoulder. That overlap sells the depth, but every word must stay readable.
- Small second block in `front`, low in the picture.
- One accent word per sentence, with `"accent_size": 1.3`.
- Use `ring` for one short phrase only (2 to 4 words), around the head. Everything else stays in straight blocks.
- Enter: mostly `drop`. `punch` for the strongest word of the video, `strike` when the voice says "no" or "not".
- Colours that work: white plus one strong colour that is NOT the colour of the clothes.
- The keyword of the call to action stays on screen until the end.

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
