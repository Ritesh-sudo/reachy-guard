"""Step 5: ROBOT guard - scan the room, follow unknown faces, alert with a saved clip.

Usage:
  .venv/bin/python 06_robot_guard.py --source webcam   # laptop webcam = the robot's "eyes" (sim demo)
  .venv/bin/python 06_robot_guard.py --source robot    # the robot's own camera (real robot / sim camera)
  add --headless on the robot (no screen). For voice arming use 07_voice_guard.py.

The Reachy Mini daemon must already be running (simulator or real robot).
Press q in the video window (or Ctrl+C) to quit; the head returns to centre.
"""
import argparse
import os
import sys

from reachy_mini import ReachyMini

from faces import FaceTools, load_enrolled
from guard_core import Guard, RobotSource, WebcamSource


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["webcam", "robot"], default="webcam")
    parser.add_argument("--headless", action="store_true",
                        help="no video window (use over SSH / on the robot); stop with Ctrl+C")
    args = parser.parse_args()
    # Also go headless automatically on Linux when there is no display to draw on.
    show = not args.headless and (sys.platform == "darwin" or bool(os.environ.get("DISPLAY")))
    if not show:
        print("Headless mode: no video window. Stop with Ctrl+C.")

    enrolled = load_enrolled()
    if not enrolled:
        sys.exit("Nobody enrolled yet. Run: .venv/bin/python 03_enroll.py yourname")
    print("Allowed people:", ", ".join(enrolled))
    tools = FaceTools()

    with ReachyMini(media_backend="default") as mini:
        source = WebcamSource() if args.source == "webcam" else RobotSource(mini)
        guard = Guard(mini, source, tools, enrolled, show)
        try:
            while guard.step() != "quit":
                pass
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            source.close()
            guard.stop()


if __name__ == "__main__":
    main()
