"""Step 4: GUARD mode - alert when an unknown face is seen.

What it does:
  * watches the webcam, labelling each face allowed / UNKNOWN
  * keeps the last few seconds of video in memory (the "pre-roll")
  * when an UNKNOWN face is seen in several frames in a row, it starts an alert:
      records a few more seconds, saves everything as a video clip in alerts/,
      and notifies you
  * then waits a cooldown so one visitor doesn't trigger 50 alerts

Press q in the video window to quit.
"""
import collections
import os
import sys
import time
from datetime import datetime

import cv2

from alerts import notify, save_clip
from faces import FaceTools, load_enrolled, best_match

# ---- Settings you can tune -------------------------------------------------
CONFIRM_FRAMES = 8        # UNKNOWN must appear in this many frames in a row.
                          # Stops one blurry frame from setting off an alarm.
PRE_ROLL_SECONDS = 3      # video kept from BEFORE the trigger
POST_ROLL_SECONDS = 8     # video recorded AFTER the trigger
COOLDOWN_SECONDS = 30     # quiet period after an alert finishes
ALERT_DIR = "alerts"
# -----------------------------------------------------------------------------


def main():
    enrolled = load_enrolled()
    if not enrolled:
        sys.exit("Nobody enrolled yet. Run: .venv/bin/python 03_enroll.py yourname")
    print("Allowed people:", ", ".join(enrolled))

    tools = FaceTools()
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        sys.exit("Could not open the webcam (check camera permission for your terminal).")
    os.makedirs(ALERT_DIR, exist_ok=True)

    pre_roll = collections.deque()      # (timestamp, frame) of recent video
    unknown_streak = 0
    recording = None                    # list of (timestamp, frame) while an alert records
    record_until = 0.0
    cooldown_until = 0.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        now = time.time()

        # --- look at every face in this frame ---
        saw_unknown = False
        for face in tools.detect(frame):
            x, y, w, h = face[:4].astype(int)
            name, score = best_match(tools, tools.embed(frame, face), enrolled)
            if name:
                colour, label = (0, 200, 0), f"{name} {score:.2f}"
            else:
                colour, label = (0, 0, 255), f"UNKNOWN {score:.2f}"
                saw_unknown = True
            cv2.rectangle(frame, (x, y), (x + w, y + h), colour, 2)
            cv2.putText(frame, label, (x, max(y - 8, 15)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)

        # --- keep the rolling pre-roll buffer ---
        pre_roll.append((now, frame.copy()))
        while pre_roll and now - pre_roll[0][0] > PRE_ROLL_SECONDS:
            pre_roll.popleft()

        # --- alert state machine: WATCHING -> RECORDING -> COOLDOWN -> WATCHING ---
        if recording is not None:
            recording.append((now, frame.copy()))
            state = "RECORDING"
            if now >= record_until:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = os.path.join(ALERT_DIR, f"unknown_{stamp}.mp4")
                saved = save_clip(recording, path)
                notify("Unknown person detected in your room", path if saved else "(clip failed)")
                recording = None
                unknown_streak = 0
                cooldown_until = now + COOLDOWN_SECONDS
        elif now < cooldown_until:
            state = f"COOLDOWN {int(cooldown_until - now)}s"
        else:
            state = "WATCHING"
            unknown_streak = unknown_streak + 1 if saw_unknown else 0
            if unknown_streak >= CONFIRM_FRAMES:
                print("Unknown face confirmed - recording...")
                recording = list(pre_roll)          # start with the pre-roll video
                record_until = now + POST_ROLL_SECONDS

        cv2.putText(frame, state, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    (0, 0, 255) if recording is not None else (255, 255, 255), 2)
        cv2.imshow("Guard (q to quit)", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
