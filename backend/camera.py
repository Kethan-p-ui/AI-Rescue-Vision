"""Threaded video source with automatic, safe reconnection. Always releases the device on stop()."""
import os
import threading
import time
from urllib.parse import urlparse

import cv2

ALLOWED_SCHEMES = {"rtsp", "rtsps", "http", "https"}


def validate_stream_url(url: str) -> str:
    p = urlparse(url or "")
    if p.scheme.lower() not in ALLOWED_SCHEMES or not p.netloc:
        raise ValueError("Stream URL must start with rtsp://, http:// or https://")
    return url


def list_cameras(max_index=5):
    """Probe the first few webcam indexes (quick, but may take a second or two)."""
    found = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(i)
        if cap.isOpened():
            found.append({"index": i, "name": f"Camera {i}"})
        cap.release()
    return found


class VideoSource:
    """kind: 'webcam' (value=index) or 'stream' (value=url). status: connecting|connected|reconnecting|stopped."""

    def __init__(self, kind, value, reconnect_delay=2.0):
        self.kind, self.value, self.reconnect_delay = kind, value, reconnect_delay
        self.status, self.error = "connecting", None
        self._frame, self._fid, self._seen = None, 0, 0
        self._stop, self._cv = False, threading.Condition()
        self._thread = threading.Thread(target=self._run, daemon=True)

    @property
    def label(self):
        return f"Webcam {self.value}" if self.kind == "webcam" else f"Stream {self._safe_url()}"

    def _safe_url(self):  # never echo credentials embedded in a URL
        p = urlparse(str(self.value))
        return f"{p.scheme}://{p.hostname}{':' + str(p.port) if p.port else ''}{p.path}"

    def _open(self):
        if self.kind == "webcam":
            idx = int(self.value)
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(idx)
        else:
            os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
            cap = cv2.VideoCapture(validate_stream_url(self.value))
        if not cap.isOpened():
            cap.release()
            return None
        return cap

    def _run(self):
        cap = None
        while not self._stop:
            if cap is None:
                try:
                    cap = self._open()
                except Exception as e:
                    cap, self.error = None, str(e)
                if cap is None:
                    self.status = "reconnecting"
                    self.error = self.error or "Cannot open source"
                    time.sleep(self.reconnect_delay)
                    continue
                self.status, self.error = "connected", None
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.release()
                cap, self.status, self.error = None, "reconnecting", "Stream lost - reconnecting"
                time.sleep(self.reconnect_delay)
                continue
            with self._cv:
                self._frame, self._fid = frame, self._fid + 1
                self._cv.notify_all()
        if cap is not None:
            cap.release()  # camera released here
        self.status = "stopped"

    def start(self):
        self._thread.start()
        return self

    def read(self, timeout=1.0):
        """Newest unseen frame, or None on timeout (source down)."""
        with self._cv:
            if not self._cv.wait_for(lambda: self._fid != self._seen or self._stop, timeout):
                return None
            self._seen = self._fid
            return None if self._frame is None else self._frame.copy()

    def stop(self):
        self._stop = True
        with self._cv:
            self._cv.notify_all()
        if self._thread.is_alive():
            self._thread.join(timeout=5)
