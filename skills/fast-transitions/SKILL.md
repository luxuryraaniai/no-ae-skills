---
name: fast-transitions
description: Joins video clips with fast smooth transitions: camera whip, zoom punch, glitch, flash, with matching whoosh sounds. Use for transitions between scenes, whip pan, glitch cut, seamless loop.
---

# Fast transitions: whip, zoom, glitch, flash

Each transition takes only 8 frames and most of the movement happens in 3 or 4 of them, so it feels fast and never blocks the voice.

## Recipe
- `whip` = the camera snaps sideways into the next place. The best default. `whip_up` = the same, upwards.
- `zoom` = punch through into the next scene. Good before a reveal or on a drop of the song.
- `glitch` = digital tear with split colours. Good for tech topics, once or twice per video.
- `flash` = white camera flash. Good for photos and outfit changes.
- Use one main transition for the whole video and at most one other for the big moment.
- Cut on a beat of the song when nobody speaks. When somebody speaks, cut between two sentences.
- Works without text: leave `text` out. For clips without a person or with a locked camera set `"track": false, "cutout": false`, which is much faster.
- `"loop": true` uses the same transition to jump back to the first picture.

## Add your own
Open `scripts/transitions.py`. Write a function that gets both pictures and the progress 0 to 1, and add its name to `ALL`.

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
