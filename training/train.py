"""Fine-tune YOLOv8 for aerial person detection (transfer learning from yolov8n.pt).
Example (Colab / GPU):  python training/train.py --epochs 100 --imgsz 960
Small-object tips: larger --imgsz (960/1280), mosaic augmentation (default), scale augmentation, optional --tile-train via SAHI."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "training" / "dataset.yaml"))
    ap.add_argument("--model", default=str(ROOT / "models" / "yolov8n.pt"))
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default=None, help="e.g. 0 or cpu; default auto")
    ap.add_argument("--name", default="aerial_person")
    ap.add_argument("--freeze", type=int, default=10, help="freeze first N layers for the first (transfer-learning) run; 0 = full fine-tune")
    a = ap.parse_args()
    from ultralytics import YOLO
    model = YOLO(a.model)
    model.train(data=a.data, epochs=a.epochs, imgsz=a.imgsz, batch=a.batch, device=a.device, project=str(ROOT / "runs"), name=a.name,
                freeze=a.freeze or None, classes=[0], patience=30,
                # augmentation useful for aerial scenes
                mosaic=1.0, scale=0.6, fliplr=0.5, flipud=0.5, degrees=15, hsv_h=0.015, hsv_s=0.6, hsv_v=0.4, translate=0.1)
    best = ROOT / "runs" / a.name / "weights" / "best.pt"
    print(f"\nTraining finished. Best weights: {best}\nEvaluate with: python training/evaluate.py --model {best}")


if __name__ == "__main__":
    main()
