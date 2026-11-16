"""Step 6b: VOICE-CONTROLLED guard.

  "Reachy, secure my room"  -> the guard arms (anyone can say this: arming is harmless)
  "Reachy, I am here"       -> the guard disarms, BUT ONLY IF the robot also sees your face.
                               Voice alone is not proof of who is speaking - an intruder
                               could say the same words - so without your face it refuses,
                               stays armed, and sends a "disarm attempt rejected" alert.

Every arm / disarm / rejection / shutdown sends a text-only message to your phone (ntfy),
so a disarm you didn't make can't go unnoticed.

Usage:
  .venv/bin/python 07_voice_guard.py --source webcam     # simulator demo with your webcam
  .venv/bin/python 07_voice_guard.py --source robot --headless   # on the real robot
"""
import argparse
import os
import queue
import sys
import time

from reachy_mini import ReachyMini

from alerts import push
from faces import FaceTools, load_enrolled
from guard_core import Guard, RobotSource, WebcamSource
from voice import VoiceListener

IDLE, ARMED = "IDLE", "ARMED"


def decide(state, command, owner_verified):
    """The whole arm/disarm policy in one testable function.

    Returns (new_state, action) where action is one of
    "armed", "disarmed", "rejected" or None (nothing to do).
    """
    if command == "arm" and state == IDLE:
        return ARMED, "armed"
    if command == "disarm" and state == ARMED:
        if owner_verified:
            return IDLE, "disarmed"
        return ARMED, "rejected"       # heard "I am here" but did not see an allowed face
    return state, None


def wiggle(mini, times):
    """Antenna wiggle = 'I heard you'."""
    try:
        for _ in range(times):
            mini.goto_target(antennas=[0.6, -0.6], duration=0.25)
            mini.goto_target(antennas=[-0.6, 0.6], duration=0.25)
        mini.goto_target(antennas=[0.0, 0.0], duration=0.25)
    except Exception as exc:           # a failed wiggle must never break the guard
        print(f"(antenna wiggle failed: {type(exc).__name__})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["webcam", "robot"], default="webcam")
    parser.add_argument("--headless", action="store_true",
                        help="no video window (use over SSH / on the robot); stop with Ctrl+C")
    args = parser.parse_args()
    show = not args.headless and (sys.platform == "darwin" or bool(os.environ.get("DISPLAY")))

    enrolled = load_enrolled()
    if not enrolled:
        sys.exit("Nobody enrolled yet. Run: .venv/bin/python 03_enroll.py yourname")
    print("Allowed people:", ", ".join(enrolled))
    tools = FaceTools()

    state = IDLE
    with ReachyMini(media_backend="default") as mini:
        source = WebcamSource() if args.source == "webcam" else RobotSource(mini)
        guard = Guard(mini, source, tools, enrolled, show)
        voice = VoiceListener(mini)
        voice.start()
        print('\nIDLE. Say  "Reachy, secure my room"  to arm.  (Ctrl+C to quit)\n')

        try:
            while True:
                try:
                    command = voice.commands.get_nowait()
                except queue.Empty:
                    command = None

                if command:
                    print(f"[voice] heard: {command}")
                new_state, action = decide(state, command, guard.owner_verified())

                if action == "armed":
                    guard.start()                      # fresh state, head to centre
                    wiggle(mini, 2)
                    print("ARMED - guarding the room.")
                    push("Guard ARMED by voice command.", tags="lock")
                elif action == "disarmed":
                    guard.stop()
                    if show:
                        import cv2
                        cv2.destroyAllWindows()
                    wiggle(mini, 1)
                    print("DISARMED - owner verified by face. Listening for the arm phrase.")
                    push("Guard DISARMED by voice command (your face was verified).",
                         tags="unlock")
                elif action == "rejected":
                    print("Heard 'I am here' but no allowed face is visible - staying ARMED.")
                    push("Someone said the disarm phrase but your face was NOT seen. "
                         "Guard stays ARMED.", priority="high", tags="warning")
                state = new_state

                if state == ARMED:
                    if guard.step() == "quit":
                        break
                else:
                    time.sleep(0.05)                   # idle: just listening, no camera work
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            if state == ARMED:
                push("Guard program STOPPED while armed - the room is NOT guarded.",
                     priority="high", tags="warning")
            voice.stop()
            source.close()
            guard.stop()


if __name__ == "__main__":
    main()
