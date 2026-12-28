---
name: talking-clip-prompts
description: Writes the script, image prompts and video prompts for AI talking clips that are easy to track and edit with 3D text. Use before the text skills when the person has no clips yet.
---

# Talking clip prompts

The text skills need clips with free space, a sharp room and one clean camera move. This skill writes the prompts for them. It works with any image tool and any image-to-video tool that can speak. Do not generate anything yourself unless the person asks for it: it costs them credits.

Work in three stages and wait for the person after each one.

## Stage 1: script and scene plan
- 60 to 75 words for 25 to 30 seconds. One short sentence per scene, 6 to 9 scenes.
- Last sentence: Comment "KEYWORD" and I will send you ...
- Loop ending (optional): the last word leads back into the first sentence ("because ...").
- Give a table: scene, sentence, place, camera move, text idea.

## Stage 2: one image prompt per scene
Describe the place here and only here.
```
Use the attached image as the character reference. Keep the face, hair, make-up and outfit exactly the same. Ultra-realistic landscape 16:9 photograph, shot in-camera. Mid shot from the hips up, the face large, sharp and detailed, about one quarter of the picture height. The person [stands / sits] in [place], looking into the camera, [expression], [hands]. [Background in one sentence, darker than the outfit]. Large empty space above the head and on both sides. [One object] close to the camera at the [lower left / right edge]. [Light]. 35mm lens, eye level, everything sharp from front to back. Natural skin texture, light film grain. No text, no logos, no watermark, no other people, no background blur, no plastic skin.
```
Why: empty space is for the text, the near object gives depth for the tracker, sharp walls give it points to follow. For reels write "vertical 9:16".

## Stage 3: one video prompt per scene
Do NOT describe the place again, or objects start to melt and move.
```
The video begins exactly from the attached image. One continuous take, no cuts. [Landscape 16:9]. Duration [4 to 6] seconds.
The person says, one time only: "[sentence]". Natural voice, lively pace, only this one voice, silent background.
Camera: one single [move]. The speed is steady and energetic from the first frame to the last, one direction only, with natural 3D parallax. A real camera moving through space, never a lens zoom.
The background stays the same solid place. Nothing appears, melts or changes shape. Everything stays sharp.
The person stays on the same spot, keeps eye contact, blinks naturally and moves at normal speed. On the word "[word]": [one gesture].
No on-screen text, no subtitles, no captions, no watermark, no icons, no other people.
```

| Move | Words | Limit |
|---|---|---|
| Static | completely locked-off on a tripod | any |
| Push in | travels straight toward the person, ends chest up | 4 s |
| Orbit | short curve from a slight left angle to a slight right angle | 25 to 30 degrees |
| Sideways | travels from right to left | 4 s, small |
| Roll | rotates around the lens axis, about 30 degrees | 4 s |
| Pull out | moves up and away, the person still fills half of the height | 4 s |

## Check every clip
- Near things and the background move differently. If everything only gets bigger it is a zoom: make it again.
- The face is sharp, no word is said twice, no captions in the picture.
- About 2 to 2.5 words per second.

Then use one of the text skills: opus-3d-text, curve-text, motion-tracked-text or morph-text.
