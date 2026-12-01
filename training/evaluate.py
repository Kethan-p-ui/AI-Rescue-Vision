"""Measure a model on a labelled split and write the REAL numbers to storage/metrics.json (shown on the dashboard).
  python training/evaluate.py --model models/yolov8n.pt --split val
  python training/evaluate.py --compare models/yolov8n.pt runs/aerial_person/weights/best.pt
Nothing is estimated or hard-coded: if you never run this script the dashboard says 'Not evaluated'."""
import argparse
import json
import shutil
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORAGE = ROOT / "storage"


def evaluate(model_path, data, split, imgsz, conf):
    from ultralytics import YOLO
    model = YOLO(str(model_path))
    names = model.names
    person = next((int(i) for i, n in names.items() if str(n).lower() == "person"), None)
    if person is None:
        raise SystemExit("Model has no 'person' class")
    kw = dict(data=data, split=split, imgsz=imgsz, conf=conf, plots=True, verbose=False, project=str(ROOT / "runs"), name="eval", exist_ok=True)
    if len(names) > 1:  # COCO-style multi-class model evaluated on a single-class person dataset
        kw["classes"] = [person]
    r = model.val(**kw)
    b = r.box
    res = {"model": Path(model_path).name, "dataset": Path(data).name, "split": split, "imgsz": imgsz, "conf": conf,
           "precision": float(b.mp), "recall": float(b.mr), "map50": float(b.map50), "map50_95": float(b.map),
           "images": int(getattr(r, "seen", 0)), "evaluated_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    cm = Path(r.save_dir) / "confusion_matrix.png"
    if cm.is_file():
        STORAGE.mkdir(exist_ok=True)
        shutil.copy(cm, STORAGE / "confusion_matrix.png")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "models" / "yolov8n.pt"))
    ap.add_argument("--data", default=str(ROOT / "training" / "dataset.yaml"))
    ap.add_argument("--split", default="val", choices=["val", "test"])
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.001, help="low conf is standard for mAP computation")
    ap.add_argument("--compare", nargs=2, metavar=("BASELINE", "FINETUNED"))
    a = ap.parse_args()
    if a.compare:
        rows = [evaluate(m, a.data, a.split, a.imgsz, a.conf) for m in a.compare]
        print(f"\n{'model':28}{'P':>8}{'R':>8}{'mAP50':>8}{'mAP50-95':>10}")
        for r in rows:
            print(f"{r['model']:28}{r['precision']:8.3f}{r['recall']:8.3f}{r['map50']:8.3f}{r['map50_95']:10.3f}")
        (STORAGE / "comparison.json").write_text(json.dumps(rows, indent=2))
        res = rows[-1]
    else:
        res = evaluate(a.model, a.data, a.split, a.imgsz, a.conf)
        print(json.dumps(res, indent=2))
    (STORAGE / "metrics.json").write_text(json.dumps(res, indent=2))
    print(f"\nSaved {STORAGE / 'metrics.json'} - the Model Performance page now shows these measured values.")


if __name__ == "__main__":
    main()
