"""Живой Марк для сайта: тело, лапа и закрытые глаза отдельными картинками. Лапу качает и глаза закрывает CSS (.live-cat).

    python tools/live_cats.py        # assets/mark/live/*.webp и content/live_cats.json, потом python tools/build.py

Зачем слои, а не анимированный WebP: браузер двигает готовые картинки на видеокарте (60 к/с), всё весит десятки КБ и
начинает двигаться сразу. Анимированный WebP показывает ничего или один кадр, пока не скачается целиком, и крутится рывками.

Лапа состоит из двух картинок: «line» — силуэт с тёмным контуром ПОД телом, «arm» — сама лапа без контура НАД телом.
Вместе они дают тот же рисунок, что цельная поза: контур не рвётся и не перечёркивает плечо.
Нужны: rsvg-convert, Pillow.
"""
import concurrent.futures as cf
import copy
import io
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
HOME = Path("/Users/macbook")
WS = HOME / "Marks workshop/assets/images/mascot/poses/g"
SRC = {
    "host": WS / "mark_wave.svg",
    "artist": ROOT.parent.parent / "01_Mark_Character/04_Art_Studio_artist/mark_artist_hello.svg",
    "trains": HOME / "Marks Trains/art/mark/engineer_A_wave.svg",
}
NS = "{http://www.w3.org/2000/svg}"
SHOULDER = (664, 606)              # плечо поднятой лапы на холсте 1024, вокруг него она качается
SIZE, HEIGHT = 1600, 520           # растр и высота картинки на сайте (как у остальных Марков)
EYES = (372, 300, 652, 416)        # область глаз на холсте 1024
ET.register_namespace("", NS[1:-1])


def group(root):
    return next(g for g in root if g.tag == NS + "g" and "markRing" in g.get("filter", ""))


def is_arm(e):
    d = e.get("d", "") + "".join(c.get("d", "") for c in e)
    return (d.startswith("M664,606") or "translate(813.2 393.3)" in e.get("transform", "")
            or d.startswith("M715.13") or (e.get("cx"), e.get("cy")) == ("664", "606"))


def is_eye(e):
    return e.tag in (NS + "ellipse", NS + "circle") and 385 < float(e.get("cx", 0)) < 640 and 345 < float(e.get("cy", 0)) < 380 \
        and e.get("fill") in ("#fff", "#4A2814", "#140A06")


def render(root):
    png = subprocess.run(["rsvg-convert", "-w", str(SIZE)], input=ET.tostring(root), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def variant(root, keep, shadow=True, ring=True, lids=False):
    r = copy.deepcopy(root)
    g = group(r)
    if lids:
        first = next(i for i, e in enumerate(g) if is_eye(e))
        for d in ("M390,363 Q424,383 458,363", "M566,363 Q600,383 634,363"):
            g.insert(first, ET.Element(NS + "path", {"d": d, "fill": "none", "stroke": "#4A2410", "stroke-width": "10", "stroke-linecap": "round"}))
    for e in list(g):
        if e.tag != NS + "clipPath" and (not keep(e) or (lids and is_eye(e))):
            g.remove(e)
    if not ring:
        del g.attrib["filter"]
    if not shadow:
        for e in [e for e in r if e.tag == NS + "ellipse"]:
            r.remove(e)
    return render(r)


def bbox(im):
    return im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()


def main():
    out = ROOT / "assets/mark/live"
    out.mkdir(parents=True, exist_ok=True)
    data = {}
    for name, src in SRC.items():
        root = ET.parse(src).getroot()
        full = render(root)
        b = bbox(full)
        b = (b[0] - 6, b[1] - 6, b[2] + 6, b[3] + 6)
        bw, bh = b[2] - b[0], b[3] - b[1]
        k = HEIGHT / bh
        s = SIZE / 1024
        with cf.ThreadPoolExecutor(4) as ex:
            body = ex.submit(variant, root, lambda e: not is_arm(e))
            line = ex.submit(variant, root, is_arm, False, True)
            arm = ex.submit(variant, root, is_arm, False, False)
            lids = ex.submit(variant, root, lambda e: not is_arm(e), True, True, True)
        layers = {"body": (body.result(), b), "line": (line.result(), bbox(line.result())), "arm": (arm.result(), bbox(arm.result())),
                  "lids": (lids.result(), tuple(round(v * s) for v in EYES))}
        data[name] = {"w": round(bw * k), "h": HEIGHT}
        kb = 0
        for key, (im, c) in layers.items():
            im = im.crop(c)
            size = (max(1, round(im.width * k)), max(1, round(im.height * k)))
            f = out / f"{name}-{key}.webp"
            im.resize(size, Image.LANCZOS).save(f, "WEBP", quality=90, method=6)
            kb += f.stat().st_size / 1024
            pos = {"left": (c[0] - b[0]) / bw * 100, "top": (c[1] - b[1]) / bh * 100, "width": (c[2] - c[0]) / bw * 100}
            data[name][key] = {"css": ";".join(f"{p}:{v:.2f}%" for p, v in pos.items()), "w": size[0], "h": size[1]}
            if key in ("line", "arm"):
                data[name][key]["css"] += ";transform-origin:%.1f%% %.1f%%" % (
                    (SHOULDER[0] * s - c[0]) / (c[2] - c[0]) * 100, (SHOULDER[1] * s - c[1]) / (c[3] - c[1]) * 100)
        print(f"  {name}: {data[name]['w']}x{HEIGHT}, {kb:.0f} KB")
    (ROOT / "content/live_cats.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
