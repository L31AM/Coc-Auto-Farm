import logging
import os

import cv2

from utils import bundle_dir, configure_runtime_env

logger = logging.getLogger(__name__)

# Characters EasyOCR is allowed to return when reading a resource value.
# Letters are included so an abbreviated value like "1.2M" is not silently
# truncated to "12" by a digits-only allowlist.
_OCR_ALLOWLIST = "0123456789.,KMBkmb"

_SUFFIX_MULTIPLIERS = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}

# No single base or raid holds more loot than this. A bigger read is an OCR
# slip (e.g. a trailing "8" read as "B" turns 123,458 into 12,345 billion), so
# it is treated as unreadable instead of passing every threshold.
MAX_LOOT_VALUE = 100_000_000


def configure_easyocr_paths():
    """
    Point EasyOCR at the weights shipped inside the bundle.

    EasyOCR downloads ``craft_mlt_25k.pth`` and ``english_g2.pth`` into
    ``~/.EasyOCR/model`` the first time it runs, which needs internet access
    and stalls for minutes. The packaged build carries the same two files, so
    we set ``EASYOCR_MODULE_PATH`` before easyocr is imported (the path is
    read at import time) and it picks them up instead of downloading.

    Must be called *before* ``import easyocr``. Does nothing when the
    weights are absent, which lets EasyOCR fall back to its normal download.
    """
    if os.environ.get("EASYOCR_MODULE_PATH"):
        return

    data_dir = os.path.join(bundle_dir(), "easyocr_data")
    if not os.path.isdir(os.path.join(data_dir, "model")):
        return

    os.environ["EASYOCR_MODULE_PATH"] = data_dir
    logger.debug(f"EasyOCR weights directory set to {data_dir}")


def parse_loot_number(text: str) -> str:
    """
    Convert raw OCR text for a resource value into a plain integer string.

    Handles thousands separators ("1,234,567", "1.234.567") and abbreviated
    values ("650K", "1.2M", "3.5B"). Returns "0" when nothing numeric is found.

    Examples:
        "1,234,567" -> "1234567"
        "+650K"     -> "650000"
        "1.2M"      -> "1200000"
        "Gold"      -> "0"
        "12345B"    -> "0"   (above MAX_LOOT_VALUE: an OCR slip)
    """
    value = _parse_loot_int(text)
    return str(value) if value <= MAX_LOOT_VALUE else "0"


def _parse_loot_int(text: str) -> int:
    if not text:
        return 0

    cleaned = (
        text.strip().lower().replace(",", "").replace(" ", "").replace("+", "")
    )
    if not cleaned:
        return 0

    suffix = cleaned[-1]
    if suffix in _SUFFIX_MULTIPLIERS:
        core = cleaned[:-1]
        try:
            value = float(core) * _SUFFIX_MULTIPLIERS[suffix]
        except ValueError:
            digits = "".join(ch for ch in core if ch.isdigit())
            value = float(digits or "0") * _SUFFIX_MULTIPLIERS[suffix]
        return int(round(value))

    # No multiplier: every separator is a thousands separator, so drop all
    # non-digits ("1.234.567" and "1,234,567" both become "1234567").
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    return int(digits or "0")


class VisionManager:
    """
    Manages YOLO inference and EasyOCR reading.
    Removes globals: model, reader
    Pure inference only — no retry logic, no window handling.
    """

    def __init__(self, config):
        """
        Initialize with config. Models are NOT loaded until load() is called.
        
        Args:
            config: AppConfig with model_path, gpu
        """
        self.config = config
        self.model = None
        self.reader = None
    
    def load(self):
        """
        Lazy-load YOLO model and EasyOCR reader.
        Call this before first detect() or read_number() call.
        """
        if self.model is None:
            try:
                configure_runtime_env()
                from ultralytics import YOLO

                self.model = YOLO(self.config.model_path)
            except Exception as e:
                raise RuntimeError(f"Failed to load YOLO model from '{self.config.model_path}': {e}")

        if self.reader is None:
            try:
                import torch

                configure_easyocr_paths()
                import easyocr

                use_gpu = torch.cuda.is_available() if self.config.gpu is None else self.config.gpu
                self.reader = easyocr.Reader(['en'], gpu=use_gpu)
            except Exception as e:
                raise RuntimeError(f"Failed to load EasyOCR reader: {e}")
    
    def detect_with_details(self, frame, class_names, conf=None):
        """
        Run YOLO inference on frame, returning centers and bounding boxes.

        Args:
            frame: np.ndarray, BGR format
            class_names: list of class name strings to filter for
            conf: confidence threshold. If None, uses config.conf

        Returns:
            dict: {class_name: [{"center": (cx, cy), "bbox": (x1, y1, x2, y2)}, ...]}
        """
        if self.model is None:
            self.load()

        if conf is None:
            conf = self.config.conf

        result = self.model.predict(source=frame, conf=conf, verbose=False)
        detections = {}

        for box in result[0].boxes:
            class_id = int(box.cls.item())
            class_name = str(self.model.names[class_id])

            if class_name in class_names:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                cx = x1 + (x2 - x1) / 2
                cy = y1 + (y2 - y1) / 2

                if class_name not in detections:
                    detections[class_name] = []
                detections[class_name].append({
                    "center": (cx, cy),
                    "bbox": (x1, y1, x2, y2)
                })

        return detections

    def _preprocess(self, region):
        """
        Prepare a small resource-value crop for OCR: upscale short crops so the
        glyphs are large enough for the recognizer, then convert to grayscale.
        """
        h, w = region.shape[:2]
        if h and h < 64:
            scale = 64.0 / h
            region = cv2.resize(
                region,
                (max(1, int(w * scale)), 64),
                interpolation=cv2.INTER_CUBIC,
            )
        return cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)

    def read_number(self, frame, bbox):
        """
        OCR a region of the frame to extract a number.

        Args:
            frame: np.ndarray, BGR format
            bbox: tuple (x1, y1, x2, y2) - region to OCR

        Returns:
            str: the value as a plain integer string (separators removed,
            abbreviations expanded), or "0" if nothing readable.
        """
        raw = self.read_text(frame, bbox, _OCR_ALLOWLIST)
        value = parse_loot_number(raw)
        logger.debug(f"OCR bbox={tuple(bbox)} raw={raw!r} -> {value}")
        return value

    def read_text(self, frame, bbox, allowlist):
        """OCR the (x1, y1, x2, y2) region; '' if empty or unreadable."""
        if self.reader is None:
            self.load()

        x1, y1, x2, y2 = bbox
        region = frame[y1:y2, x1:x2]
        if region.size == 0:
            return ""

        ocr_result = self.reader.readtext(
            self._preprocess(region), detail=0, allowlist=allowlist
        )
        # EasyOCR can split a value into several fragments; keep them all.
        return " ".join(str(part) for part in ocr_result) if ocr_result else ""


def red_zone_mask(before, after, threshold=25, min_area=0.01):
    """
    The red no-deploy zone, from two frames taken just before and just after
    a tap on a forbidden spot (the game then tints that zone red).

    Compares how much redder each pixel got, keeps the biggest connected red
    region (animations elsewhere only make small specks) and returns it as a
    bool array, or None when no region covers at least ``min_area`` of the
    screen (the tint was missed).
    """
    import numpy as np

    b = before.astype(np.int16)
    a = after.astype(np.int16)

    def redness(f):
        return f[:, :, 2] - (f[:, :, 0] + f[:, :, 1]) // 2

    mask = ((redness(a) - redness(b)) > threshold).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n <= 1:
        return None
    biggest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[biggest, cv2.CC_STAT_AREA] < min_area * mask.size:
        return None
    return labels == biggest


def find_icon(frame, template, y_from, threshold=0.7):
    """
    Look for ``template`` (a small picture, same colour format as ``frame``)
    in the part of ``frame`` below ``y_from`` (the troop bar).

    Returns ``((x, y), score)``: the centre of the best match and its score
    (0..1), or ``(None, score)`` when the best score is below ``threshold``
    (e.g. the hero is upgrading and not in the bar).
    """
    strip = frame[max(0, int(y_from)):, :]
    th, tw = template.shape[:2]
    if strip.shape[0] < th or strip.shape[1] < tw:
        return None, 0.0
    scores = cv2.matchTemplate(strip, template, cv2.TM_CCOEFF_NORMED)
    _, best, _, (x, y) = cv2.minMaxLoc(scores)
    if best < threshold:
        return None, float(best)
    return (x + tw // 2, int(y_from) + y + th // 2), float(best)
