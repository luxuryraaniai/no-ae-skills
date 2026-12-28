# Full guide: from talking clips to finished video

Everything is described in one file, `project.json`. The scripts read it and make the video. Paths are relative to that file.

## 1. Setup (one time)

Pick the way the person works. Never spend credits or use a paid generation tool: every step below is free.

**A. Claude (claude.ai with code execution, the desktop app, or Claude Code)**
```
python scripts/install.py
```
Clips are the files the person attached. In claude.ai the cutout model comes from github.com. If that download is refused, tell the person to allow `github.com` and `release-assets.githubusercontent.com` under Settings > Capabilities, or set `"cutout": false` and use only text in front.

**B. Higgsfield Katana (cloud sandbox through the Higgsfield connector)**
Run every command with the `sandbox_exec` tool. It is free: do not call any generate, upscale or remove-background tool.
1. Get the skill into the sandbox: `git clone --depth 1 https://github.com/YOUR-GITHUB-NAME/no-ae-skills /home/user/skills-repo` and use `/home/user/skills-repo/skills/<this skill>/scripts`.
2. `python3 scripts/install.py`
3. Clips: the person uploads them with the upload widget. Download each media URL with `curl` into the job folder.
4. Render with `background: true` and `size: "xl"`, then look at the log every minute. A command stops after 15 minutes, so use `render 13` and run it again until it says ready.
5. Upload `final.mp4` with `media_upload`, `curl -X PUT`, `media_confirm`, then show it.

Test the setup without any clip: `python scripts/demo.py demo` and `python scripts/make.py demo/project.json render`.

## 2. Look at the clips

One sentence per clip works best. Good clips: 1080p, the person in a mid shot (hips up), free wall or sky around the head, everything in focus, one smooth camera move in one direction.

## 3. Get the exact time of every word

```
python scripts/words.py clip1.mp4 "The exact words of this clip"
```
It prints `This@0.70 sentence@1.05 ...`, ready to paste. The seconds count from the start of that clip. Write numbers as words. Check that the times go up and look sensible, and compare them with the script.

## 4. Write project.json

```json
{
  "size": [1920, 1080],
  "scale": 1.0,
  "transition": "whip",
  "loop": false,
  "clips": { "1": "clip1.mp4", "2": "clip2.mp4" },
  "colors": { "text": ["#ffffff", "#ffecf3"], "accent": ["#ffd6e6", "#ff5c9e", "#ee1e70"], "side": "#78103e", "glow": 0.6, "depth": 0.11 },
  "music": { "file": "song.mp3", "start": 9.2, "db": -24 },
  "shots": [
    { "clip": "1", "from": 0.4, "to": 3.3, "darken": 0.8, "faster": [[1.6, 2.1, 2]], "hits": [1.05], "text": [ ... ] },
    { "clip": "2", "from": 0.1, "to": 3.0, "transition": "glitch", "text": [ ... ] }
  ]
}
```

| Field | Meaning |
|---|---|
| `size` | `[1920, 1080]` for landscape, `[1080, 1920]` for reels. All positions use these pixels |
| `scale` | 1.333 gives a 2K file |
| `clips` | a file, or `{"file": "a.mp4", "track": false, "cutout": false}` for a fixed camera or no person |
| `font` | path to your own .ttf or .otf (default: Jost Black, free licence) |
| `transition` | `whip`, `whip_up`, `zoom`, `glitch`, `flash` or `cut`. In a shot it is used when that shot starts |
| `loop` | the end runs back into the first picture. The first shot must start at 0.4 s or later |
| `from`, `to` | part of the clip, in clip seconds. Leave 0.1 s before the first word and 0.3 s after the last one |
| `faster` | `[from, to, 2]` plays a silent pause twice as fast. Only silence, never speech |
| `darken` | 0.7 to 0.9 makes the room darker behind the person |
| `hits` | seconds with a deep impact sound. One or two in a video |
| `keep_pictures` | true: picture cards stay still while the scene changes behind them |
| `sfx` | false = no effects, or a folder with your own sounds (see sfx.py) |
| `music.start` | second of the song where the video begins. The volume stays constant |

### Text styles

Words are written as `word@second`. `*word@second` uses the accent colour. `_` keeps two words together (`After_Effects@3.4`).

**block**: solid words that land one by one
`{"style": "block", "words": "I@.7 gave@.9 / *Claude@1.2", "x": 480, "y": 330, "size": 130, "layer": "behind", "enter": "drop", "end": 3.0}`
- `/` starts a new line. `x`, `y` = middle of the block. `size` = height of a capital letter.
- `layer`: `behind` the person or in `front`.
- `enter`: `drop`, `rise`, `slide`, `punch`, `focus`.
- `ring`: 300 puts the words on a circle with that radius around `x`, `y`. `turn` rotates it (degrees).
- `strike`: second when a line crosses the words out. `align`: left, center, right. `accent_size`: 1.3 makes accent words bigger.
- `follow`: 0 = fixed in the room, 1 = travels with the person. Default 0.5.

**curve**: a sentence that rides on a curved line
`{"style": "curve", "words": "you@.3 can@.5 *curve@.8 every@1.1 word@1.4", "points": "arch", "size": 120, "grow": [0.7, 1.3], "layer": "weave"}`
- `points`: `arch` (over the head), `wave`, `rise`, `smile` (under the face), or your own list `[[x, y], [x, y], ...]` in pixels.
- `layer`: `front`, `behind`, or `weave` (every second word goes behind the person).

**morph**: one centred sentence that melts into the next one
`{"style": "morph", "y": 900, "size": 105, "letters": true, "lines": [["This@.7 *sentence@1.05 changes@1.4", 2.5], ["into@2.7 *this@2.9", null]]}`
- Each line: the words, and the second it starts to change (last one: `null`). Put the change 0.1 to 0.3 s after the last word is spoken.
- An empty line `["", null]` makes the text disappear, for example into pictures.
- `letters`: true = every letter arrives in a wave. false = words float up, accent words still arrive letter by letter.

**pictures**: cards that pop out of the text
`{"style": "pictures", "images": ["a.jpg", "b.jpg", "c.jpg"], "in": 2.7, "out": 5.0, "x": 960, "y": 640, "size": 260, "from_y": 900}`
- `from_y` = height of the text they come out of. `"pop": false` when they already stood there in the shot before.
- `"border": 0, "round": 0` shows a transparent PNG, for example a logo.

## 5. Check, look, fix, render

```
python scripts/make.py project.json check
python scripts/make.py project.json preview 0.8 2.4 5.1
python scripts/make.py project.json strip 2.3
python scripts/make.py project.json render
```
1. `check` lists words that are cut at the edge, cover the face or start outside their shot. Fix all of them.
2. `preview`: open preview.jpg and look at a busy moment of every shot. `strip` shows an animation step by step.
3. In claude.ai one command can run only a few minutes. Use `render 3` and repeat it until it says ready. Finished parts are kept.
4. Watch for: no word before the voice, every spoken word is on screen, nothing overlaps, the face is never covered.

## Problems

| Problem | Fix |
|---|---|
| `WEAK` camera | the room is blurry or the move is too wild. Use `"follow": 0.9`, or `"track": false` for a locked camera |
| text slides on the wall | lower `follow` towards 0 |
| text leaves the picture | raise `follow`, make `size` smaller or move `x`, `y` |
| words too long for the line | split the sentence in two lines |
| word times are wrong | the script must match the voice exactly. Correct a time by hand if needed |
| hair edges look rough | put the text in front, or use a clip with a calmer background |
