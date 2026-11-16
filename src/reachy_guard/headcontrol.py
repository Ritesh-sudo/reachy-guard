"""Head control for guard mode: SCAN the room, FOLLOW unknown faces.

Pure maths lives in small functions so it can be tested without a robot.
Angles are degrees. Sign convention (verified against the SDK's look_at_image in
the simulator): a pixel to the RIGHT of centre means NEGATIVE yaw, a pixel ABOVE
centre means NEGATIVE pitch.
"""
import math
import numpy as np

# Safety limits we impose ourselves (tighter than the robot's own limits).
# Head-only motion: the robot allows at most a 65 degree head-vs-body yaw gap.
YAW_LIMIT = 60.0
PITCH_LIMIT = 25.0

SCAN_AMPLITUDE = 40.0     # sweep +/- this many degrees of yaw
SCAN_PERIOD = 14.0        # seconds for one full left-right-left sweep
MAX_SPEED = 45.0          # never turn faster than this (deg/s): fast = blurry video
FOLLOW_GAIN = 0.6         # fraction of the measured error corrected per update
DEADBAND = 2.0            # ignore errors smaller than this (deg) to avoid jitter
LOST_SECONDS = 3.0        # after losing the intruder, keep looking before scanning


def pixel_to_angles(u, v, width, height, K=None):
    """Pixel -> (yaw, pitch) offset in degrees from the camera's centre line.

    K is the 3x3 camera matrix for a (width x height) image. If unknown (e.g. a
    laptop webcam) we assume the same field of view as the simulated camera.
    """
    if K is None:
        fx, fy, cx, cy = float(width), float(height), width / 2, height / 2
    else:
        fx, fy, cx, cy = K[0][0], K[1][1], K[0][2], K[1][2]
    yaw = -math.degrees(math.atan((u - cx) / fx))
    pitch = math.degrees(math.atan((v - cy) / fy))
    return yaw, pitch


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


class HeadController:
    """Decides where the head should point and moves it a limited step per update.

    camera_moves_with_head=True  (real robot / sim camera): the camera sees the
        result of every move, so each update corrects only part of the *remaining* error.
    camera_moves_with_head=False (laptop-webcam demo): the camera never moves, so
        the face position maps directly to an absolute head angle.
    """

    def __init__(self, mini, camera_moves_with_head=True):
        self.mini = mini
        self.closed_loop = camera_moves_with_head
        self.yaw = 0.0
        self.pitch = 0.0
        self.mode = "SCAN"
        self._scan_t0 = None
        self._last_seen = -1e9
        self._last_update = None

    # ---- decisions --------------------------------------------------------
    def _target_for_follow(self, face_uv, frame_wh, K):
        w, h = frame_wh
        d_yaw, d_pitch = pixel_to_angles(face_uv[0], face_uv[1], w, h, K)
        if self.closed_loop:
            if abs(d_yaw) < DEADBAND:
                d_yaw = 0.0
            if abs(d_pitch) < DEADBAND:
                d_pitch = 0.0
            return (self.yaw + FOLLOW_GAIN * d_yaw,
                    self.pitch + FOLLOW_GAIN * d_pitch)
        return d_yaw, d_pitch

    def _target_for_scan(self, now):
        if self._scan_t0 is None:
            self._scan_t0 = now
        phase = 2 * math.pi * (now - self._scan_t0) / SCAN_PERIOD
        return SCAN_AMPLITUDE * math.sin(phase), 0.0

    # ---- one update step --------------------------------------------------
    def update(self, now, unknown_face_uv=None, frame_wh=None, K=None):
        """Call every frame. unknown_face_uv = pixel centre of the face to follow, or None."""
        dt = 0.05 if self._last_update is None else min(now - self._last_update, 0.25)
        self._last_update = now

        if unknown_face_uv is not None:
            self._last_seen = now
            self.mode = "FOLLOW"
            ty, tp = self._target_for_follow(unknown_face_uv, frame_wh, K)
        elif now - self._last_seen < LOST_SECONDS:
            self.mode = "SEARCH"          # just lost them: hold still and look
            ty, tp = self.yaw, self.pitch
        else:
            if self.mode != "SCAN":
                self._scan_t0 = None      # restart the sweep from where we are
                self.mode = "SCAN"
            ty, tp = self._target_for_scan(now)

        ty = clamp(ty, -YAW_LIMIT, YAW_LIMIT)
        tp = clamp(tp, -PITCH_LIMIT, PITCH_LIMIT)

        # Speed limit: move toward the target, but never faster than MAX_SPEED.
        step = MAX_SPEED * dt
        self.yaw += clamp(ty - self.yaw, -step, step)
        self.pitch += clamp(tp - self.pitch, -step, step)

        if self.mini is not None:            # no robot: just track the angles
            from reachy_mini.utils import create_head_pose
            self.mini.set_target(head=create_head_pose(
                yaw=self.yaw, pitch=self.pitch, degrees=True))

    def reset(self):
        if self.mini is not None:
            from reachy_mini.utils import create_head_pose
            self.mini.goto_target(head=create_head_pose(), duration=1.0)
        self.yaw = self.pitch = 0.0


def pose_to_yaw_pitch(T):
    """Read yaw/pitch (degrees) back out of a 4x4 head pose (used in tests)."""
    R = np.asarray(T)[:3, :3]
    return (math.degrees(math.atan2(R[1, 0], R[0, 0])),
            math.degrees(math.asin(-R[2, 0])))
