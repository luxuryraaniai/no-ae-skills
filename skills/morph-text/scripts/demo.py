"""Test your setup without any clip:  python demo.py [folder]
Draws a small 3D room filmed by a moving camera, then writes a project.json that shows every text style."""
import _lib  # noqa: F401
import json
import math
import os
import subprocess as sp
import sys

import cv2
import numpy as np

W, H, F = 1920, 1080, 1500.0


def wall(w, h, base, seed):
    r = np.random.default_rng(seed)
    im = np.full((h, w, 3), base, np.float32)
    im += cv2.resize(r.normal(0, 5, (h // 60, w // 60, 1)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)[..., None]
    im += r.normal(0, 3, (h, w, 1))
    return im


def room(colour, seed):
    b = np.array(colour, np.float32)
    back, floor = wall(2400, 1100, b, seed), wall(2400, 1400, b * 0.55, seed + 1)
    r = np.random.default_rng(seed)
    for x in range(120, 2300, 330):
        y, w, h = int(r.integers(560, 640)), int(r.integers(130, 230)), int(r.integers(170, 300))
        cv2.rectangle(back, (x, y), (x + w, y + h), (b * 0.35).tolist(), -1)
        cv2.rectangle(back, (x + 12, y + 12), (x + w - 12, y + h - 12), (b * 1.25 + 15).tolist(), -1)
        for _ in range(5):
            p = (int(r.integers(x + 25, x + w - 25)), int(r.integers(y + 25, y + h - 25)))
            cv2.circle(back, p, int(r.integers(6, 22)), r.integers(40, 220, 3).tolist(), -1)
    for x in range(0, 2400, 200):
        cv2.line(floor, (x, 0), (x, 1400), (b * 0.38).tolist(), 5)
    for y in range(0, 1400, 175):
        cv2.line(floor, (0, y), (2400, y), (b * 0.38).tolist(), 5)
    return back, floor


def film(path, colour, seed, move, seconds):
    back, floor = room(colour, seed)
    p = sp.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "24", "-i", "-", "-f", "lavfi", "-t", str(seconds),
                  "-i", "anullsrc=r=48000:cl=stereo", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], stdin=sp.PIPE)
    n = int(seconds * 24)
    y, x = np.mgrid[0:H, 0:W]
    light = (1.15 - 0.55 * np.hypot((x - W * 0.5) / W, (y - H * 0.4) / H))[..., None].astype(np.float32)
    for k in range(n):
        u = k / (n - 1) - 0.5
        cam, yaw = np.array([move[0] * u, -0.05, move[1] * u]), math.radians(move[2] * u)
        R = np.array([[math.cos(yaw), 0, -math.sin(yaw)], [0, 1, 0], [math.sin(yaw), 0, math.cos(yaw)]])
        fr = np.zeros((H, W, 3), np.float32)
        for tex, Q in ((floor, [[-5, 1.0, 4.2], [5, 1.0, 4.2], [5, 1.0, 1.2], [-5, 1.0, 1.2]]), (back, [[-5, -3.5, 4.2], [5, -3.5, 4.2], [5, 1.0, 4.2], [-5, 1.0, 4.2]])):
            c = (np.array(Q) - cam) @ R.T
            q = np.stack([W / 2 + F * c[:, 0] / c[:, 2], H / 2 + F * c[:, 1] / c[:, 2]], 1).astype(np.float32)
            h, w = tex.shape[:2]
            M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), q)
            m = cv2.warpPerspective(np.ones((h, w), np.float32), M, (W, H))[..., None]
            fr = fr * (1 - m) + cv2.warpPerspective(tex, M, (W, H), flags=cv2.INTER_AREA) * m
        p.stdin.write(np.clip(fr * light, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    p.wait()


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "demo"
    os.makedirs(d, exist_ok=True)
    os.chdir(d)
    rooms = [("1", (96, 70, 40), 3, (0.7, 0.2, 9)), ("2", (58, 60, 118), 8, (0.1, 1.0, 0)), ("3", (90, 92, 36), 5, (-0.7, 0.1, -9)), ("4", (110, 52, 74), 9, (0.5, 0.5, 6))]
    for name, col, seed, mv in rooms:
        film(f"{name}.mp4", col, seed, mv, 3.2)
    for i, (a, b) in enumerate((((255, 160, 90), (90, 40, 160)), ((120, 220, 200), (30, 90, 140)), ((255, 190, 210), (150, 40, 90)))):
        g = np.linspace(0, 1, 600)[:, None, None] * (np.array(b[::-1], float) - a[::-1]) + a[::-1]
        im = np.repeat(g, 600, 1).astype(np.uint8)
        cv2.circle(im, (300, 300), 130, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.imwrite(f"card{i + 1}.png", im)
    no = {"cutout": False}
    json.dump({
        "size": [W, H], "transition": "whip", "clips": {n: dict(no, file=f"{n}.mp4") for n, *_ in rooms},
        "shots": [
            {"clip": "1", "from": 0.1, "to": 2.9, "text": [{"style": "block", "words": "solid@.3 blocks@.55 / *drop@.9 into@1.2 / the@1.4 room@1.6", "x": 690, "y": 540, "size": 100, "layer": "front"},
                                                          {"style": "block", "words": "around@1.0 and@1.3 around@1.5", "x": 1430, "y": 620, "size": 78, "ring": 235, "layer": "front"}]},
            {"clip": "2", "from": 0.1, "to": 2.9, "text": [{"style": "curve", "words": "words@.3 can@.55 ride@.8 on@1.05 a@1.2 *curve@1.35", "points": "wave", "size": 92, "grow": [0.7, 1.35]}]},
            {"clip": "3", "from": 0.1, "to": 3.1, "transition": "glitch", "keep_pictures": True, "text": [
                {"style": "morph", "y": 900, "size": 130, "letters": True, "lines": [["this@.2 *sentence@.45 becomes@.8", 1.4], ["three@1.55 *pictures@1.75", 2.15], ["", None]]},
                {"style": "pictures", "images": ["card1.png", "card2.png", "card3.png"], "in": 2.28, "x": 960, "y": 560, "size": 330, "from_y": 900}]},
            {"clip": "4", "from": 0.1, "to": 3.0, "text": [
                {"style": "pictures", "images": ["card1.png", "card2.png", "card3.png"], "pop": False, "in": -1, "out": 0.9, "x": 960, "y": 560, "size": 330, "from_y": 900},
                {"style": "morph", "y": 900, "size": 130, "lines": [["then@.2 *words@.5 again@.8", 1.7], ["no@1.85 heavy@2.0 *editing@2.2", None]]}]}]},
        open("project.json", "w"), indent=1)
    print(f"demo is ready. Next: python {os.path.join(os.path.dirname(os.path.abspath(__file__)), 'make.py')} {d}/project.json render")
