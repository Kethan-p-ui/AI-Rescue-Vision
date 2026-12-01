"""Convert an aerial human-detection dataset to YOLO format (single class: person) with train/val/test splits.

VisDrone-DET:  python training/prepare_dataset.py --format visdrone --src VisDrone2019-DET-train --out datasets/aerial_person
               (categories 1=pedestrian and 2=people are mapped to class 0 'person'; 'ignored regions' (0) are skipped)
Pascal-VOC XML (e.g. HERIDAL):  --format voc --src <folder with images + xml> --names human person
Licences: check each dataset's licence/terms before use (VisDrone: research use; HERIDAL: request from authors).
"""
import argparse
import random
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2

IMG_EXT = {".jpg", ".jpeg", ".png"}


def yolo_line(x1, y1, x2, y2, w, h):
    return f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}"


def visdrone_labels(txt: Path, w, h):
    lines = []
    for row in txt.read_text().strip().splitlines():
        p = row.split(",")
        x, y, bw, bh, _score, cat = (float(p[i]) for i in range(6))
        if int(cat) in (1, 2) and bw > 1 and bh > 1:
            lines.append(yolo_line(x, y, x + bw, y + bh, w, h))
    return lines


def voc_labels(xml: Path, w, h, names):
    lines = []
    for obj in ET.parse(xml).getroot().findall("object"):
        if obj.findtext("name", "").strip().lower() in names:
            b = obj.find("bndbox")
            x1, y1, x2, y2 = (float(b.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax"))
            lines.append(yolo_line(x1, y1, x2, y2, w, h))
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", choices=["visdrone", "voc"], required=True)
    ap.add_argument("--src", required=True, help="folder containing images (and labels: annotations/ for VisDrone, xml next to images for VOC)")
    ap.add_argument("--out", default="datasets/aerial_person")
    ap.add_argument("--names", nargs="*", default=["human", "person"])
    ap.add_argument("--split", nargs=3, type=float, default=[0.8, 0.1, 0.1])
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    images = sorted(p for p in src.rglob("*") if p.suffix.lower() in IMG_EXT)
    random.Random(a.seed).shuffle(images)  # fixed seed -> reproducible split
    n = len(images)
    cuts = {"train": images[: int(n * a.split[0])], "val": images[int(n * a.split[0]): int(n * (a.split[0] + a.split[1]))],
            "test": images[int(n * (a.split[0] + a.split[1])):]}
    kept = skipped = 0
    for split, files in cuts.items():
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)
        for img in files:
            label = (img.parent.parent / "annotations" / f"{img.stem}.txt") if a.format == "visdrone" else img.with_suffix(".xml")
            if not label.exists():
                skipped += 1
                continue
            h, w = cv2.imread(str(img)).shape[:2]
            lines = visdrone_labels(label, w, h) if a.format == "visdrone" else voc_labels(label, w, h, {x.lower() for x in a.names})
            shutil.copy(img, out / "images" / split / img.name)
            (out / "labels" / split / f"{img.stem}.txt").write_text("\n".join(lines))  # empty file = background image
            kept += 1
    print(f"Converted {kept} images ({skipped} skipped without labels) -> {out}")
    print("Next: edit training/dataset.yaml 'path:' if needed, then python training/train.py")


if __name__ == "__main__":
    main()
