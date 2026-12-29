from pathlib import Path
from threading import Lock
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps
from io import BytesIO

folder = Path(__file__).parent / "models"
lock = Lock()
det = rec = None


def load():
    global det, rec
    if rec is None:
        det = cv.FaceDetectorYN.create(
            str(next(folder.glob("face_detection*.onnx"))), "", (320, 320), 0.78
        )
        rec = cv.FaceRecognizerSF.create(
            str(next(folder.glob("face_recognition*.onnx"))), ""
        )


def scan(raw, enroll=False, pose=False):
    with Image.open(BytesIO(raw)) as img:
        if (
            img.format not in ("JPEG", "PNG", "WEBP")
            or img.width * img.height > 25000000
        ):
            raise ValueError()
        src = cv.cvtColor(
            np.array(ImageOps.exif_transpose(img).convert("RGB")), cv.COLOR_RGB2BGR
        )
    h, w = src.shape[:2]
    light = cv.cvtColor(cv.resize(src, (96, 72)), cv.COLOR_BGR2GRAY).mean()
    if 12 < light < 78:
        src = cv.LUT(
            src, np.array([255 * (i / 255) ** 0.72 for i in range(256)], dtype=np.uint8)
        )
    boxes = []
    with lock:
        load()

        def detect(im, x, y):
            a, b = im.shape[:2]
            scale = min(
                1.4 if not enroll and max(a, b) <= 1024 else 1, 1440 / max(a, b)
            )
            small = cv.resize(im, None, fx=scale, fy=scale)
            det.setInputSize((small.shape[1], small.shape[0]))
            faces = det.detect(small)[1]
            if faces is None:
                return
            for row in faces:
                row[:14] /= scale
                row[[0, 4, 6, 8, 10, 12]] += x
                row[[1, 5, 7, 9, 11, 13]] += y
                boxes.append(row)

        detect(src, 0, 0)
        if max(h, w) > 1024:
            for y in range(0, h, 800):
                for x in range(0, w, 800):
                    if min(w - x, h - y) > 100:
                        detect(src[y : y + 1024, x : x + 1024], x, y)
        if not boxes:
            return []
        keep = cv.dnn.NMSBoxes(
            [r[:4].tolist() for r in boxes], [float(r[14]) for r in boxes], 0.77, 0.35
        )
        result = []
        for i in np.ravel(keep)[:250]:
            r = boxes[i]
            face = rec.alignCrop(src, r)
            blur = cv.Laplacian(cv.cvtColor(face, cv.COLOR_BGR2GRAY), cv.CV_64F).var()
            vec = None
            x, y, bw, bh = r[:4]
            clipped = x < 0 or y < 0 or x + bw > w or y + bh > h
            brightness = cv.cvtColor(face, cv.COLOR_BGR2GRAY).mean()
            reason = None
            if clipped or abs(r[4] - r[6]) < bw * 0.18:
                reason = "Partial view"
            elif min(bw, bh) < (85 if enroll else 36):
                reason = "Too distant"
            elif blur <= 22:
                reason = "Blurred"
            elif brightness < 30 or brightness > 238:
                reason = "Check lighting"
            if reason is None:
                v = rec.feature(face).flatten()
                vec = v / np.linalg.norm(v)
            box = [float(n) for n in r[:4] / [w, h, w, h]]
            # Nose offset relative to the midpoint between the eyes.
            offset = float((r[8] - (r[4] + r[6]) / 2) / max(abs(r[6] - r[4]), 1))
            # Nose position along the eye-to-mouth axis, normalized for distance.
            eyes = (r[5] + r[7]) / 2
            pitch = float((r[9] - eyes) / max((r[11] + r[13]) / 2 - eyes, 1))
            result.append(
                (box, vec, offset, pitch, reason)
                if pose
                else (box, vec, reason)
                if reason
                else (box, vec)
            )
        return result


def match(v, profiles):
    if v is None:
        return None, None, "Unclear"
    scores = sorted(
        [
            (float(np.max(p.reshape(-1, len(v)) @ v)), sid)
            for sid, p in profiles.items()
        ],
        reverse=True,
    )
    if not scores:
        return None, None, "Unknown"
    score, sid = scores[0]
    if score < 0.48 or (len(scores) > 1 and score - scores[1][0] < 0.08):
        return None, round(score, 3), "Unknown" if score < 0.48 else "Review"
    return sid, round(score, 3), "Suggested"
