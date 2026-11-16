"""Step 3b: RECOGNISE faces - green = allowed, red = UNKNOWN.

The number next to each label is the similarity score, so you can see how close
each face is to the threshold. Press q to quit.
"""
import sys
import time
import cv2
from faces import FaceTools, FaceTracker, load_enrolled, make_scorer, MATCH_THRESHOLD

enrolled = load_enrolled()
if not enrolled:
    sys.exit("Nobody enrolled yet. Run: .venv/bin/python 03_enroll.py yourname")
print("Allowed people:", ", ".join(enrolled))

tools = FaceTools()
tracker = FaceTracker(make_scorer(tools, enrolled))
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    sys.exit("Could not open the webcam (check camera permission for your terminal).")

while True:
    ok, frame = cap.read()
    if not ok:
        break

    for r in tracker.update(frame, tools.detect(frame), time.time()):
        x, y, w, h = r["box"]
        raw = f"{r['raw']:.2f}" if r["raw"] is not None else "--"
        if r["status"] == "allowed":
            colour, label = (0, 200, 0), f"{r['name'] or 'allowed'} avg {r['score']:.2f} (now {raw})"
        elif r["status"] == "unknown":
            colour, label = (0, 0, 255), f"UNKNOWN avg {r['score']:.2f} (now {raw})"
        else:
            colour, label = (160, 160, 160), f"checking... (now {raw})"
        cv2.rectangle(frame, (x, y), (x + w, y + h), colour, 2)
        cv2.putText(frame, label, (x, max(y - 8, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)

    cv2.putText(frame, f"threshold {MATCH_THRESHOLD}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.imshow("Recognise (q to quit)", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
