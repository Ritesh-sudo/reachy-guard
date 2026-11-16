"""Run the guard: webcam-only, with a Reachy Mini robot, and/or with voice arming."""
import contextlib
import os
import queue
import sys
import time

from .alerts import push
from .enroll import enroll
from .faces import FaceTools, load_enrolled
from .guard_core import Guard, RobotSource, WebcamSource

IDLE, ARMED = "IDLE", "ARMED"

ROBOT_HELP = ("The robot features need an extra package. Install with:\n"
              '    pipx install "reachy-guard[robot]"   (or: pip install "reachy-guard[robot]")')
VOICE_HELP = ("Voice control needs extra packages. Install with:\n"
              '    pipx install "reachy-guard[robot,voice]"   (or: pip install "reachy-guard[robot,voice]")')


def decide(state, command, owner_verified):
    """The whole arm/disarm policy in one testable function.

    "Reachy, secure my room" arms (anyone may say it: arming is harmless).
    "Reachy, I am here" disarms ONLY if an allowed face is also seen - voice alone is
    not proof of who is speaking.

    Returns (new_state, action); action is "armed", "disarmed", "rejected" or None.
    """
    if command == "arm" and state == IDLE:
        return ARMED, "armed"
    if command == "disarm" and state == ARMED:
        if owner_verified:
            return IDLE, "disarmed"
        return ARMED, "rejected"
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


def ensure_enrolled():
    """Return the enrolled people, walking a first-time user through enrolment."""
    enrolled = load_enrolled()
    if enrolled:
        return enrolled
    if not sys.stdin.isatty():
        sys.exit("Nobody is enrolled yet. Run:  reachy-guard enroll <your-name>")
    print("Welcome! Nobody is enrolled yet, so the guard would treat everyone as a stranger.")
    name = input("Let's enroll you. Your name: ").strip()
    if not name:
        sys.exit("No name given.")
    enroll(name)
    enrolled = load_enrolled()
    if not enrolled:
        sys.exit("Enrolment didn't complete. Run:  reachy-guard enroll <your-name>")
    return enrolled


def _open_robot():
    try:
        from reachy_mini import ReachyMini
    except ImportError:
        sys.exit(ROBOT_HELP)
    return ReachyMini(media_backend="default")


def run_guard(robot=False, camera=None, voice=False, headless=False):
    if voice:
        robot = True
    camera = camera or ("robot" if robot else "webcam")
    if camera == "robot" and not robot:
        sys.exit("--camera robot needs --robot.")
    show = not headless and (sys.platform == "darwin" or bool(os.environ.get("DISPLAY")))
    if not show:
        print("Headless mode: no video window. Stop with Ctrl+C.")

    enrolled = ensure_enrolled()
    print("Allowed people:", ", ".join(enrolled))
    tools = FaceTools()

    if voice:
        try:
            from .voice import VoiceListener
        except ImportError:
            sys.exit(VOICE_HELP)
        VoiceListener.preload()          # download/verify the speech model before the robot starts

    with (_open_robot() if robot else contextlib.nullcontext(None)) as mini:
        source = RobotSource(mini) if camera == "robot" else WebcamSource()
        guard = Guard(mini, source, tools, enrolled, show)
        try:
            if voice:
                _voice_loop(mini, source, guard, show)
            else:
                print("Guarding. Press q in the video window (or Ctrl+C) to quit.")
                while guard.step() != "quit":
                    pass
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            source.close()
            guard.stop()


def _voice_loop(mini, source, guard, show):
    from .voice import VoiceListener
    state = IDLE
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
                guard.start()
                wiggle(mini, 2)
                print("ARMED - guarding the room.")
                push("Guard ARMED by voice command.", tags="lock")
            elif action == "disarmed":
                guard.stop()
                wiggle(mini, 1)
                print("DISARMED - owner verified by face. Listening for the arm phrase.")
                push("Guard DISARMED by voice command (your face was verified).", tags="unlock")
            elif action == "rejected":
                print("Heard 'I am here' but no allowed face is visible - staying ARMED.")
                push("Someone said the disarm phrase but your face was NOT seen. "
                     "Guard stays ARMED.", priority="high", tags="warning")
            state = new_state

            if state == ARMED:
                if guard.step() == "quit":
                    break
            else:
                time.sleep(0.05)               # idle: just listening, no camera work
    finally:
        if state == ARMED:
            push("Guard program STOPPED while armed - the room is NOT guarded.",
                 priority="high", tags="warning")
        voice.stop()
