"""Шоурил главной без замерших мест и с «Поездами Марка».

    python tools/reel_trim.py        # assets/video/showreel.mp4 и content/showreel.json, потом python tools/build.py

Берёт сборку tools/build_reel.py из git (коммит SRC), убирает отрезки, где картинка стоит (TwoMeows 1,6 с, пекарня 1 с,
заставка в конце), и вставляет перед концовкой «Поезда» в той же рамке телефона. Стыки по 0,3-0,5 с внахлёст.
Нужны ffmpeg, Pillow и запись «Поездов» (если её нет: python3 _tools/media/media.py pull <путь>).
"""
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = "a5f3ea3:assets/video/showreel.mp4"
SRC_JSON = "a5f3ea3:content/showreel.json"
TRAIN = Path("/Users/macbook/Marks Trains/tools/promo/clips_raw_iphone/animals.mov")
TRAIN_AT, TRAIN_LEN = 5.2, 4.4
INNER = (96, 100, 1088, 504)       # экран телефона в кадре 1280x720
# (начало, конец, нахлёст со следующим куском); None = «Поезда»
PARTS = [(0, 3.8, .3), (5.2, 16.4, .3), (17.3, 31.9, .5), (None, None, .5), (32.7, 33.6, .3), (34.1, 34.86, 0)]


def main():
    git = lambda ref: subprocess.run(["git", "-C", str(ROOT), "show", ref], capture_output=True, check=True).stdout
    chapters = json.loads(git(SRC_JSON))
    with tempfile.TemporaryDirectory() as tmp:
        src, mask = Path(tmp) / "src.mp4", Path(tmp) / "mask.png"
        src.write_bytes(git(SRC))
        x, y, w, h = INNER
        m = Image.new("L", (w * 4, h * 4), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), 33 * 4, fill=255)
        m.resize((w, h), Image.LANCZOS).save(mask)
        f, at, marks = [], 0.0, []
        for i, (a, b, xf) in enumerate(PARTS):
            if a is None:                # небо и рамка из соседнего куска, экран — запись «Поездов» без выреза камеры и углов
                f.append(f"[0:v]trim=27.4:{27.4 + TRAIN_LEN},setpts=PTS-STARTPTS,fps=30[bg];"
                         f"[1:v]crop=2608:1208:190:56,scale={w}:{h}:flags=lanczos,fps=30,setpts=PTS-STARTPTS,format=yuva444p[t];"
                         f"[2:v]format=gray[m];[t][m]alphamerge[tm];[bg][tm]overlay={x}:{y}:shortest=1,format=yuv420p,settb=1/30[p{i}]")
                n = TRAIN_LEN
            else:
                f.append(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS,fps=30,format=yuv420p,settb=1/30[p{i}]")
                n = b - a
            marks.append((a, b, at))
            at += n - xf
        prev, off = "p0", 0.0
        for i in range(1, len(PARTS)):
            xf, off = PARTS[i - 1][2], marks[i][2]
            f.append(f"[{prev}][p{i}]xfade=transition=fade:duration={xf}:offset={off:.3f}[x{i}]")
            prev = f"x{i}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ss", str(TRAIN_AT), "-t", str(TRAIN_LEN), "-i", str(TRAIN),
                        "-loop", "1", "-t", str(TRAIN_LEN), "-i", str(mask), "-filter_complex", ";".join(f), "-map", f"[{prev}]", "-an",
                        "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(ROOT / "assets/video/showreel.mp4")], check=True)
    out = []
    for c in chapters:
        if c["app"] == "outro":
            out.append({"app": "marks-trains", "t": round(marks[3][2] + .25, 2)})
            out.append({"app": "outro", "t": round(marks[4][2] + .25, 2)})
            continue
        a, b, t = next(m for m in marks if m[0] is not None and m[0] <= c["t"] < m[1])
        out.append({**c, "t": round(t + c["t"] - a, 2)})
    (ROOT / "content/showreel.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
