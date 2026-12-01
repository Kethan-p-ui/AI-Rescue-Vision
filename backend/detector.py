"""YOLOv8 person detector (Ultralytics). Only the COCO/model class named 'person' is used."""
import threading
from pathlib import Path

import cv2


class ModelNotFoundError(RuntimeError):
    pass


class ClassMappingError(RuntimeError):
    pass


def find_person_class(names) -> int:
    """Verify the model's class mapping and return the id of 'person'."""
    items = names.items() if isinstance(names, dict) else enumerate(names)
    for cid, name in items:
        if str(name).strip().lower() == "person":
            return int(cid)
    raise ClassMappingError(f"Model has no 'person' class (classes: {list(names)[:10]}...)")


def _positions(length, tile, step):
    if length <= tile:
        return [0]
    pos = list(range(0, length - tile + 1, step))
    if pos[-1] + tile < length:
        pos.append(length - tile)
    return pos


class Detector:
    def __init__(self, model_path):
        model_path = Path(model_path)
        if not model_path.is_file():
            raise ModelNotFoundError(f"Model file not found: {model_path}. Place yolov8n.pt in the models/ folder.")
        from ultralytics import YOLO
        import torch
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.half = self.device.startswith("cuda")
        self.model = YOLO(str(model_path))
        self.person_id = find_person_class(self.model.names)
        self.model_name = model_path.name
        self.lock = threading.Lock()

    def info(self):
        return {"model": self.model_name, "device": self.device, "person_class_id": self.person_id,
                "num_classes": len(self.model.names)}

    def _parse(self, result):
        out, boxes = [], result.boxes
        if boxes is None:
            return out
        ids = boxes.id.int().tolist() if boxes.id is not None else [None] * len(boxes)
        for i in range(len(boxes)):
            if int(boxes.cls[i]) != self.person_id:  # defensive: ignore anything not 'person'
                continue
            out.append({"bbox": [float(v) for v in boxes.xyxy[i].tolist()], "conf": float(boxes.conf[i]), "track_id": ids[i]})
        return out

    def detect(self, frame, conf, imgsz=640, track=False, tiled=False):
        """Returns [{'bbox':[x1,y1,x2,y2], 'conf':0-1 float (raw model confidence), 'track_id':int|None}]"""
        with self.lock:
            if tiled:
                return self._detect_tiled(frame, conf, imgsz)
            kw = dict(classes=[self.person_id], conf=conf, imgsz=imgsz, device=self.device, half=self.half, verbose=False)
            res = self.model.track(frame, persist=True, tracker="bytetrack.yaml", **kw) if track else self.model.predict(frame, **kw)
            return self._parse(res[0])

    def _detect_tiled(self, frame, conf, tile):
        """Sliding-window inference (20% overlap) + whole frame, merged with NMS. Helps small aerial targets."""
        h, w = frame.shape[:2]
        step = int(tile * 0.8)
        kw = dict(classes=[self.person_id], conf=conf, imgsz=tile, device=self.device, half=self.half, verbose=False)
        boxes, scores = [], []
        for y in _positions(h, tile, step):
            for x in _positions(w, tile, step):
                crop = frame[y:y + tile, x:x + tile]
                if crop.shape[0] < 64 or crop.shape[1] < 64:
                    continue
                for d in self._parse(self.model.predict(crop, **kw)[0]):
                    b = d["bbox"]
                    boxes.append([b[0] + x, b[1] + y, b[2] - b[0], b[3] - b[1]])
                    scores.append(d["conf"])
        if not boxes:
            return []
        keep = cv2.dnn.NMSBoxes(boxes, scores, conf, 0.45)
        return [{"bbox": [boxes[i][0], boxes[i][1], boxes[i][0] + boxes[i][2], boxes[i][1] + boxes[i][3]],
                 "conf": float(scores[i]), "track_id": None} for i in (keep.flatten() if len(keep) else [])]


_INFO_CACHE = {}


def inspect_model(path):
    """Cheap, cached model health check for the dashboard (does not keep a model in memory)."""
    path = Path(path)
    if not path.is_file():
        return {"status": "missing", "message": f"{path.name} not found in models/", "size_mb": None}
    key = (str(path), path.stat().st_mtime)
    if key not in _INFO_CACHE:
        try:
            det = Detector(path)
            _INFO_CACHE[key] = {"status": "ready", **det.info(), "size_mb": round(path.stat().st_size / 1e6, 2)}
            del det
        except Exception as e:  # ultralytics missing, corrupt file, bad classes
            return {"status": "error", "message": str(e), "size_mb": round(path.stat().st_size / 1e6, 2)}
    return _INFO_CACHE[key]


def annotate(frame, dets):
    """Draw boxes with 'Person NN.N%' where NN.N is the real model confidence x 100."""
    out = frame.copy()
    for d in dets:
        x1, y1, x2, y2 = (int(v) for v in d["bbox"])
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 200, 0), 2)
        label = f"Person {d['conf'] * 100:.1f}%"
        (tw, th), base = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        top = max(y1 - th - base - 4, 0)
        cv2.rectangle(out, (x1, top), (x1 + tw + 6, top + th + base + 4), (0, 200, 0), -1)
        cv2.putText(out, label, (x1 + 3, top + th + 1), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
    return out
