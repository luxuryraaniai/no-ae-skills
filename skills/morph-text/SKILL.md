---
name: morph-text
description: Makes one centred sentence that melts into the next one, turns into picture cards and back into words, on the voice. Use for morphing text, text to images, sentence captions.
---

# MORPH: a sentence that keeps changing

There is only one line of text in the whole video, always in the same place. It builds word by word, glides so it stays centred, then squeezes, goes soft and becomes the next sentence. Once, it becomes three pictures.

## Recipe
- Style `morph`, one per shot, always the same `y` (about 0.83 of the height, below the face) and the same `size`.
- 3 to 6 words per line. A sentence with more words becomes two lines that melt into each other.
- `"letters": true` for the first sentence and one more in the middle. The others float up word by word, which is calmer to read.
- One accent word per line.
- Text into pictures: end the morph with `["", null]`, start `pictures` 0.1 s later with `from_y` = the `y` of the text. In the next shot show the same pictures with `"pop": false` and an `out` second, and let the next words arrive as they shrink.
- Set `"keep_pictures": true` on the shot where the pictures appear, so they stay still during the scene change.
- `"loop": true` and a last word like "because" that leads back into the first sentence.
- Call to action: a second morph line above (`y` about 0.70) with Comment “KEYWORD” that stays until the end.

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
