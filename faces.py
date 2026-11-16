"""Shared face tools: detect faces, turn them into embeddings, compare to enrolled people."""
import glob
import os
import cv2
import numpy as np

DETECTOR_MODEL = "models/face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = "models/face_recognition_sface_2021dec.onnx"
ENROLL_DIR = "enrolled"      # one .npy file per person, holding their embeddings
DETECT_MAX_WIDTH = 640       # detect on frames shrunk to this width (0 = full size)

# SFace's authors recommend 0.363 for cosine similarity. Higher = stricter.
# Too low  -> strangers get recognised as allowed people (missed intruders).
# Too high -> you get flagged as unknown (false alarms).
MATCH_THRESHOLD = 0.5


class FaceTools:
    def __init__(self, detect_threshold=0.7):
        self.detector = cv2.FaceDetectorYN.create(
            DETECTOR_MODEL, "", (320, 320), detect_threshold)
        self.recognizer = cv2.FaceRecognizerSF.create(RECOGNIZER_MODEL, "")

    def detect(self, frame, max_width=DETECT_MAX_WIDTH):
        """Return an array with one row per face (or an empty array).

        Detection runs on a copy shrunk to at most max_width pixels wide (much
        faster, which matters on a Raspberry Pi). The boxes and landmarks are
        scaled back, so everything downstream still works in full-frame pixels
        and recognition still sees the full-resolution face.
        """
        h, w = frame.shape[:2]
        scale = 1.0
        small = frame
        if max_width and w > max_width:
            scale = max_width / w
            small = cv2.resize(frame, (max_width, int(round(h * scale))),
                               interpolation=cv2.INTER_AREA)
        sh, sw = small.shape[:2]
        self.detector.setInputSize((sw, sh))
        _, faces = self.detector.detect(small)
        if faces is None:
            return np.empty((0, 15), dtype=np.float32)
        faces = faces.copy()
        faces[:, :14] /= scale          # x, y, w, h and the 5 landmark points; not the score
        return faces

    def embed(self, frame, face_row):
        """Face -> 128 numbers describing it (the 'embedding').

        alignCrop uses the eye/nose/mouth landmarks to straighten and crop the face
        to a standard size, so a tilted head doesn't change the result much.
        """
        aligned = self.recognizer.alignCrop(frame, face_row)
        return self.recognizer.feature(aligned)          # shape (1, 128)

    def similarity(self, emb_a, emb_b):
        """Cosine similarity: 1.0 = identical direction, ~0 = unrelated."""
        return self.recognizer.match(emb_a, emb_b, cv2.FaceRecognizerSF_FR_COSINE)


def load_enrolled():
    """Return {name: array of embeddings (n, 128)} for everyone enrolled."""
    people = {}
    for path in sorted(glob.glob(os.path.join(ENROLL_DIR, "*.npy"))):
        name = os.path.splitext(os.path.basename(path))[0]
        people[name] = np.load(path)
    return people


def best_match(tools, embedding, enrolled):
    """Compare one face to everyone enrolled. Returns (name or None, best score)."""
    best_name, best_score = None, -1.0
    for name, samples in enrolled.items():
        for sample in samples:
            score = tools.similarity(embedding, sample.reshape(1, -1))
            if score > best_score:
                best_name, best_score = name, score
    if best_score >= MATCH_THRESHOLD:
        return best_name, best_score
    return None, best_score


# ---------------------------------------------------------------------------
# Temporal smoothing: judge each face over several frames, not one.
# ---------------------------------------------------------------------------
import collections
from dataclasses import dataclass, field

WINDOW = 6            # how many recent frames to average per face
MIN_OBSERVATIONS = 4  # frames needed before we are willing to say "unknown"
MIN_FACE_WIDTH = 50   # px; smaller faces are too tiny to judge reliably
MIN_DETECT_SCORE = 0.8  # blurry/odd-angle faces get a low detector score
TRACK_TIMEOUT = 1.0   # seconds without a match before a track is forgotten


@dataclass
class Track:
    box: tuple
    last_seen: float
    scores: collections.deque = field(default_factory=lambda: collections.deque(maxlen=WINDOW))
    names: collections.deque = field(default_factory=lambda: collections.deque(maxlen=WINDOW))


def _iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


class FaceTracker:
    """Follows faces from frame to frame and gives each a stable verdict.

    status is one of:
      "allowed"  - smoothed score >= threshold
      "unknown"  - enough frames seen AND smoothed score < threshold
      "checking" - not enough good frames yet to decide (never raises an alarm)
    """

    def __init__(self, scorer):
        self.scorer = scorer              # (frame, face_row) -> (name or None, score)
        self.tracks = []

    def update(self, frame, faces, now):
        self.tracks = [t for t in self.tracks if now - t.last_seen < TRACK_TIMEOUT]
        results = []
        used = set()
        for face in faces:
            box = tuple(int(v) for v in face[:4])
            det_score = float(face[-1])

            # match this detection to the existing track it overlaps most
            best, best_iou = None, 0.3
            for i, t in enumerate(self.tracks):
                if i not in used:
                    o = _iou(box, t.box)
                    if o > best_iou:
                        best, best_iou = i, o
            if best is None:
                self.tracks.append(Track(box=box, last_seen=now))
                best = len(self.tracks) - 1
            used.add(best)
            track = self.tracks[best]
            track.box, track.last_seen = box, now

            # only good-quality frames contribute to the verdict
            good = box[2] >= MIN_FACE_WIDTH and det_score >= MIN_DETECT_SCORE
            raw = None
            if good:
                name, raw = self.scorer(frame, face)
                track.scores.append(raw)
                track.names.append(name)

            if track.scores:
                smooth = sum(track.scores) / len(track.scores)
                # most common name among recent frames that matched someone
                named = [n for n in track.names if n]
                name = max(set(named), key=named.count) if named else None
            else:
                smooth, name = 0.0, None

            if len(track.scores) >= MIN_OBSERVATIONS:
                status = "allowed" if smooth >= MATCH_THRESHOLD else "unknown"
            elif track.scores and smooth >= MATCH_THRESHOLD:
                status = "allowed"        # confident early: no need to wait
            else:
                status = "checking"
            results.append({"box": box, "status": status, "name": name,
                            "score": smooth, "raw": raw, "n": len(track.scores)})
        return results


def make_scorer(tools, enrolled):
    """Scorer used by FaceTracker: face -> (best matching name, raw score)."""
    def scorer(frame, face_row):
        emb = tools.embed(frame, face_row)
        best_name, best_score = None, -1.0
        for name, samples in enrolled.items():
            for s in samples:
                sc = tools.similarity(emb, s.reshape(1, -1))
                if sc > best_score:
                    best_name, best_score = name, sc
        return (best_name if best_score >= MATCH_THRESHOLD else None), best_score
    return scorer
