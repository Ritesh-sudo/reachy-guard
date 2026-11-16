"""The guard itself, as a reusable object: scan the room, follow unknown faces,
alert with a saved clip. Used by 06_robot_guard.py (always on) and
07_voice_guard.py (armed / disarmed by voice).

    guard = Guard(mini, source, tools, enrolled, show)
    guard.start()          # head to centre, fresh state
    guard.step()           # call in a loop: one frame in, head moved, alerts handled
    guard.owner_verified() # has an ALLOWED face been clearly seen in the last few seconds?
    guard.stop()
"""
import collections
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np

from alerts import AlertGate, clip_dir, notify, purge_old_clips, save_clip
from faces import MIN_OBSERVATIONS, FaceTracker, make_scorer
from headcontrol import HeadController

CONFIRM_FRAMES = 8
PRE_ROLL_SECONDS = 3
POST_ROLL_SECONDS = 8
COOLDOWN_SECONDS = 30
OWNER_GRACE_SECONDS = 15        # an allowed person counts as "here" this long after last seen
ALERT_DIR = clip_dir()          # set CLIP_DIR in .env to store clips elsewhere
PURGE_EVERY_SECONDS = 3600      # delete expired clips once an hour
STATUS_EVERY_SECONDS = 10       # how often the status line prints


class WebcamSource:
    """Laptop webcam. It does NOT move with the robot's head."""
    camera_moves_with_head = False

    def __init__(self):
        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            sys.exit("Could not open the webcam (check camera permission for your terminal).")

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def camera_matrix(self, frame_wh):
        return None            # unknown: headcontrol assumes the sim camera's field of view

    def close(self):
        self.cap.release()


class RobotSource:
    """The robot's own camera. It is mounted on the head, so it moves with it."""
    camera_moves_with_head = True

    def __init__(self, mini):
        self.mini = mini

    def read(self):
        return self.mini.media.get_frame()      # None until the stream is ready

    def camera_matrix(self, frame_wh):
        cam = self.mini.media.camera
        if cam is None or cam.K is None:
            return None
        sx = frame_wh[0] / cam.resolution[0]    # scale if the frame size differs
        sy = frame_wh[1] / cam.resolution[1]
        K = np.array(cam.K, dtype=float)
        K[0] *= sx
        K[1] *= sy
        return K

    def close(self):
        pass


class Guard:
    def __init__(self, mini, source, tools, enrolled, show):
        self.mini, self.source, self.tools, self.enrolled, self.show = (
            mini, source, tools, enrolled, show)
        self.head = HeadController(mini, camera_moves_with_head=source.camera_moves_with_head)
        os.makedirs(ALERT_DIR, exist_ok=True)
        print(f"Clips are saved to: {os.path.abspath(ALERT_DIR)}")
        self.start()

    # ---- lifecycle --------------------------------------------------------
    def start(self):
        """Fresh state: forget old tracks/alerts, head to centre."""
        self.tracker = FaceTracker(make_scorer(self.tools, self.enrolled))
        self.gate = AlertGate(CONFIRM_FRAMES, POST_ROLL_SECONDS, COOLDOWN_SECONDS,
                              OWNER_GRACE_SECONDS)
        self.pre_roll = collections.deque()
        self.owner_seen_at = -1e9
        self.last_purge = 0.0
        self.last_status, self.frames_done, self.work_ms_total = time.time(), 0, 0.0
        self.head.reset()

    def stop(self):
        self.head.reset()
        if self.show:
            cv2.destroyAllWindows()
            cv2.waitKey(1)

    def owner_verified(self, within=5.0):
        """True if an allowed face (a well-established match, not one lucky frame)
        was seen in the last `within` seconds."""
        return time.time() - self.owner_seen_at <= within

    # ---- one frame --------------------------------------------------------
    def step(self):
        """Process one frame. Returns "quit" if the user pressed q, else None."""
        frame = self.source.read()
        if frame is None:
            time.sleep(0.02)
            return None
        frame = np.ascontiguousarray(frame)
        now = time.time()
        h, w = frame.shape[:2]

        if now - self.last_purge > PURGE_EVERY_SECONDS:
            self.last_purge = now
            removed = purge_old_clips(ALERT_DIR)
            if removed:
                print(f"Auto-delete: removed {removed} old clip(s).")

        # --- classify faces; remember the biggest UNKNOWN one to follow ---
        saw_unknown, owner_here, follow_uv, follow_area = False, False, None, 0
        t_work = time.perf_counter()
        results = self.tracker.update(frame, self.tools.detect(frame), now)
        self.work_ms_total += (time.perf_counter() - t_work) * 1000
        self.frames_done += 1
        for r in results:
            x, y, fw, fh = r["box"]
            if r["status"] == "allowed":
                colour, label = (0, 200, 0), f"{r['name'] or 'allowed'} {r['score']:.2f}"
                # Only a well-established match counts as "an allowed person is
                # here" - one lucky frame must not be able to pause the alarm.
                if r["n"] >= MIN_OBSERVATIONS:
                    owner_here = True
            elif r["status"] == "unknown":
                colour, label = (0, 0, 255), f"UNKNOWN {r['score']:.2f}"
                saw_unknown = True
                if fw * fh > follow_area:
                    follow_area = fw * fh
                    follow_uv = (x + fw / 2, y + fh / 2)
            else:
                colour, label = (160, 160, 160), "checking..."
            cv2.rectangle(frame, (x, y), (x + fw, y + fh), colour, 2)
            cv2.putText(frame, label, (x, max(y - 8, 15)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, colour, 2)
        if owner_here:
            self.owner_seen_at = now

        # --- move the head: follow the intruder, or scan the room ---
        self.head.update(now, follow_uv, (w, h), self.source.camera_matrix((w, h)))

        # --- alert state machine ---
        self.pre_roll.append((now, frame.copy()))
        while self.pre_roll and now - self.pre_roll[0][0] > PRE_ROLL_SECONDS:
            self.pre_roll.popleft()

        event = self.gate.update(now, frame, saw_unknown, owner_here, self.pre_roll)
        if event:
            kind, frames = event
            if kind == "started":
                print("Unknown face confirmed - recording...")
            elif kind == "cancelled":
                print("Allowed person is here - alert cancelled.")
            elif kind == "finished":
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = os.path.join(ALERT_DIR, f"unknown_{stamp}.mp4")
                saved = save_clip(frames, path)
                notify("Unknown person detected in your room",
                       path if saved else "(clip failed)")

        # --- status line every 10s: real speed numbers (useful on the robot) ---
        if now - self.last_status >= STATUS_EVERY_SECONDS and self.frames_done:
            fps = self.frames_done / (now - self.last_status)
            print(f"[status] {self.gate.label} | head {self.head.mode} | {fps:.1f} fps | "
                  f"face work {self.work_ms_total / self.frames_done:.0f} ms/frame")
            self.last_status, self.frames_done, self.work_ms_total = now, 0, 0.0

        if self.show:
            cv2.putText(frame, f"{self.gate.label} | head: {self.head.mode} "
                               f"yaw {self.head.yaw:+.0f} pitch {self.head.pitch:+.0f}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                        (0, 0, 255) if self.gate.label == "RECORDING" else (255, 255, 255), 2)
            cv2.imshow("Robot guard (q to quit)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                return "quit"
        return None
