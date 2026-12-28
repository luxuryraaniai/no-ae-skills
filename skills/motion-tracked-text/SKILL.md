---
name: motion-tracked-text
description: Edits fast camera-move talking clips with 3D text that stays locked through push-ins, rolls and orbits. Use for motion tracking, camera tracked text, energetic multi-scene videos.
---

# MOTION: fast camera, locked text

Every clip has one fast camera move, and the text proves that it is really tracked: it turns, comes closer and passes the camera together with the room.

## Recipe
- One sentence and one camera move per clip: push in, roll, orbit, sideways, pull out. Never two moves in one clip.
- Style `block` with a low `follow` (0.2 to 0.4), so the viewer clearly sees the text move with the room. Raise it only if the text leaves the picture.
- Match the entrance to the move: push in = `punch`, sideways = `slide`, pull out = `drop`, up = `rise`.
- Name the move with the text when the voice does ("the camera moves", "it never slips").
- Fast rhythm: 2.5 to 3.5 seconds per scene, `whip` or `zoom` between them, pauses shortened with `faster`.
- Run `check` after every change: with a fast camera, text reaches the edge quickly.
- No clips yet? The skill talking-clip-prompts writes the prompts for them.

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
