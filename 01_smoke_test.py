"""Step 1: can we connect, move the head, and get a camera frame?"""
import time
import numpy as np
from reachy_mini import ReachyMini
from reachy_mini.utils import create_head_pose

with ReachyMini(media_backend="default") as mini:
    print("Connected!")

    # yaw = rotation around the vertical axis (shaking your head "no").
    for yaw in (25, -25, 0):
        mini.goto_target(head=create_head_pose(yaw=yaw, degrees=True), duration=1.0)
        print(f"Head yaw -> {yaw} degrees")

    # The camera stream takes a moment to start, so retry briefly.
    frame = None
    for _ in range(20):
        frame = mini.media.get_frame()
        if frame is not None:
            break
        time.sleep(0.25)

    if frame is None:
        print("Camera: no frame received after 5s")
    else:
        print(f"Camera: frame shape={frame.shape} dtype={frame.dtype} "
              f"mean brightness={np.mean(frame):.1f}")
