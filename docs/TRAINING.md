# Training & evaluation guide
1. **Dataset** — VisDrone-DET (research licence) or HERIDAL (request from authors). Check licence terms first.
2. **Convert** to YOLO single-class format with fixed-seed 80/10/10 split:
   `python training/prepare_dataset.py --format visdrone --src <VisDrone folder> --out datasets/aerial_person`
   (VisDrone categories *pedestrian* and *people* → `person`.) For HERIDAL/VOC XML: `--format voc --names human`.
3. **Baseline** (measured on your split, nothing assumed):
   `python training/evaluate.py --model models/yolov8n.pt --split test --imgsz 640`
4. **Fine-tune** (transfer learning, aerial augmentation: mosaic, scale, flips, rotation):
   `python training/train.py --epochs 100 --imgsz 960 --batch 16`
   Small objects: raise `--imgsz` (960–1280) and enable *Tiled inference* in the app.
5. **Compare**: `python training/evaluate.py --compare models/yolov8n.pt runs/aerial_person/weights/best.pt --split test --imgsz 960` → table + `storage/comparison.json`; the last model's metrics and confusion matrix appear on *Model Performance*.
6. **Deploy**: copy `best.pt` to `models/` and set `MODEL_PATH`.

## Google Colab
```
!pip install ultralytics
from google.colab import drive; drive.mount('/content/drive')
!git clone <your repo> && cd AI-Rescue-Vision
# upload/copy the dataset into datasets/, models/yolov8n.pt into models/
!python training/prepare_dataset.py --format visdrone --src /content/drive/MyDrive/VisDrone --out datasets/aerial_person
!python training/train.py --epochs 100 --imgsz 960 --device 0
!python training/evaluate.py --compare models/yolov8n.pt runs/aerial_person/weights/best.pt --split test --imgsz 960
```
Download `runs/aerial_person/weights/best.pt` afterwards. Report only numbers produced by these scripts.
