"""Exact second of every spoken word.
  python words.py clip.mp4 "The exact script of this clip."
Uses faster-whisper when it is installed and its model can load, otherwise pocketsphinx, which works offline but needs the script."""
import _lib  # noqa: F401  (packages unpacked by install.py)
import math
import re
import subprocess as sp
import sys

import numpy as np

SOUNDS = [("tion", "SH AH N"), ("sh", "SH"), ("ch", "CH"), ("th", "TH"), ("ph", "F"), ("ck", "K"), ("qu", "K W"), ("ng", "NG"), ("ee", "IY"), ("ea", "IY"),
          ("oo", "UW"), ("ou", "AW"), ("ow", "OW"), ("ai", "EY"), ("ay", "EY"), ("oi", "OY"), ("au", "AO"), ("er", "ER"), ("ar", "AA R"), ("or", "AO R")]
ONE = dict(a="AE", b="B", c="K", d="D", e="EH", f="F", g="G", h="HH", i="IH", j="JH", k="K", l="L", m="M", n="N", o="AA", p="P", q="K", r="R", s="S", t="T", u="AH",
           v="V", w="W", x="K S", y="IY", z="Z")


def guess(w):
    """rough sounds for a word that is not in the dictionary (brand names, keywords)"""
    out, i = [], 0
    while i < len(w):
        for k, s in SOUNDS:
            if w.startswith(k, i):
                out.append(s)
                i += len(k)
                break
        else:
            if w[i] in ONE and not (w[i] == "e" and i == len(w) - 1 and i > 1):
                out.append(ONE[w[i]])
            i += 1
    return " ".join(out) or "AH"


def audio(src):
    return np.frombuffer(sp.check_output(["ffmpeg", "-v", "error", "-i", src, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]), np.int16)


def align(src, script):
    from pocketsphinx import Decoder
    shown = script.split()
    said = [re.sub(r"[^a-z']", "", w.lower().replace("’", "'")) for w in shown]
    pairs = [(a, b) for a, b in zip(shown, said) if b]
    if len(pairs) != len(shown):
        raise SystemExit("write numbers and signs as words in the script (5 -> five, % -> percent)")
    d = Decoder(samprate=16000, loglevel="FATAL", beam=1e-80, wbeam=1e-60, pbeam=1e-80)
    for w in sorted(set(said)):
        if d.lookup_word(w) is None:
            d.add_word(w, guess(w), True)
    d.set_align_text(" ".join(said))
    d.start_utt()
    d.process_raw(audio(src).tobytes(), full_utt=True)
    d.end_utt()
    if not d.hyp():
        raise SystemExit("the script does not match the sound of this clip. Check the words, or install faster-whisper")
    got = [(s.word, s.start_frame / 100, s.end_frame / 100) for s in d.seg() if not s.word.startswith(("<", "["))]
    return [(a, s, e) for (a, _), (_, s, e) in zip(pairs, got)]


def whisper(src):
    from faster_whisper import WhisperModel
    seg, _ = WhisperModel("small", compute_type="int8").transcribe(src, word_timestamps=True)
    return [(w.word.strip(), w.start, w.end) for s in seg for w in s.words]


def tighten(src, W):
    """move every start to the moment the sound really begins, so no word shows before the voice"""
    a = audio(src).astype(np.float32)
    n = 160
    e = np.array([math.sqrt((a[i:i + n] ** 2).mean() + 1) for i in range(0, len(a) - n, n)])
    loud = e > max(60, np.percentile(e, 95) * 0.06)
    out = []
    for w, s, t in W:
        i = int(s * 100)
        while i < len(loud) - 1 and not loud[i] and i < int(t * 100):
            i += 1
        out.append((w, i / 100, t))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    src, script = sys.argv[1], " ".join(sys.argv[2:])
    try:
        W, how = whisper(src), "faster-whisper"
    except Exception:
        if not script:
            raise SystemExit("add the script of the clip in quotes after the file name")
        W, how = align(src, script), "pocketsphinx with your script"
    W = tighten(src, W)
    print("timing by", how)
    print(" ".join(f"{re.sub(r'[.,!?;:]+$', '', w)}@{s:.2f}" for w, s, _ in W))
    print("last word ends at", round(W[-1][2], 2))
