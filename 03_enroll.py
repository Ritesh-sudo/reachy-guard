"""Step 3a: ENROLL an allowed person.

Usage:  .venv/bin/python 03_enroll.py yourname

Press SPACE to capture a sample (only works when exactly one face is visible).
Take ~10 samples and VARY things between them: turn your head a little, change
expression, move closer/further, glasses on/off. More variety = more reliable
recognition later. Press q to finish.

The saved file holds only numbers (embeddings), not photos - but it is still
biometric data about you, so treat the 'enrolled/' folder as private.
"""
import os
import sys
import cv2
import numpy as np
from faces import FaceTools, ENROLL_DIR

if len(sys.argv) not in (2, 3):
    sys.exit("Usage: 03_enroll.py <name> [--reset]")
name = sys.argv[1].lower()
reset = "--reset" in sys.argv[2:]

# Each run ADDS to the person's existing samples (so you can enrol once with
# glasses and once without). Use --reset to throw the old samples away first.
path = os.path.join(ENROLL_DIR, f"{name}.npy")
existing = np.load(path) if (os.path.exists(path) and not reset) else np.empty((0, 128), np.float32)
if len(existing):
    print(f"Found {len(existing)} existing samples for '{name}' - new ones will be added.")

# Suggested poses, shown on screen one at a time.
PROMPTS = [
    "look straight at the camera",
    "turn head slightly LEFT",
    "turn head slightly RIGHT",
    "tilt head slightly UP",
    "tilt head slightly DOWN",
    "smile",
    "neutral face, move CLOSER",
    "neutral face, move FURTHER",
    "tilt head sideways",
    "any pose you like",
]

tools = FaceTools(detect_threshold=0.9)   # stricter: only enrol clear, confident faces
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    sys.exit("Could not open the webcam (check camera permission for your terminal).")

samples = []
while True:
    ok, frame = cap.read()
    if not ok:
        break
    faces = tools.detect(frame)
    shown = frame.copy()
    for f in faces:
        x, y, w, h = f[:4].astype(int)
        cv2.rectangle(shown, (x, y), (x + w, y + h), (0, 255, 0), 2)

    status = "press SPACE" if len(faces) == 1 else f"need exactly 1 face (see {len(faces)})"
    prompt = PROMPTS[len(samples) % len(PROMPTS)]
    cv2.putText(shown, f"{name}: {len(samples)} new samples | {status}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(shown, f"Next: {prompt}", (10, 65),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    cv2.imshow("Enroll (SPACE = capture, q = finish)", shown)

    key = cv2.waitKey(1) & 0xFF
    if key == ord("q"):
        break
    if key == ord(" ") and len(faces) == 1:
        samples.append(tools.embed(frame, faces[0])[0])
        print(f"captured sample {len(samples)}")

cap.release()
cv2.destroyAllWindows()

if len(samples) < 3:
    sys.exit("Fewer than 3 new samples - nothing saved. Try again.")

os.makedirs(ENROLL_DIR, exist_ok=True)
combined = np.vstack([existing, *samples])
np.save(path, combined)
print(f"Saved. '{name}' now has {len(combined)} samples total ({len(samples)} new) in {path}")
