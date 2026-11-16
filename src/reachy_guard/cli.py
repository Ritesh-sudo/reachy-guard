"""Command line entry point: `reachy-guard`."""
import argparse
import sys

from . import __version__


def build_parser():
    p = argparse.ArgumentParser(
        prog="reachy-guard",
        description="Face-recognition guard: alerts you when an unknown person appears. "
                    "Run with no arguments to start (first run walks you through setup).")
    p.add_argument("--version", action="version", version=f"reachy-guard {__version__}")
    sub = p.add_subparsers(dest="command")

    def add_run_options(sp):
        sp.add_argument("--robot", action="store_true",
                        help="drive a Reachy Mini (head follows/scans). Needs the [robot] extra.")
        sp.add_argument("--camera", choices=["webcam", "robot"],
                        help="video source (default: webcam, or the robot's camera with --robot)")
        sp.add_argument("--voice", action="store_true",
                        help='arm/disarm by voice ("Reachy, secure my room"). Implies --robot.')
        sp.add_argument("--headless", action="store_true",
                        help="no video window (SSH / on the robot); stop with Ctrl+C")

    add_run_options(sub.add_parser("run", help="start guarding (the default command)"))
    add_run_options(p)

    e = sub.add_parser("enroll", help="add an allowed person using the webcam")
    e.add_argument("name", nargs="?", help="who is being enrolled")
    e.add_argument("--reset", action="store_true", help="discard this person's old samples first")

    sub.add_parser("people", help="list enrolled people")
    f = sub.add_parser("forget", help="delete an enrolled person's face data")
    f.add_argument("name")

    n = sub.add_parser("notify", help="set up phone alerts")
    n.add_argument("service", choices=["ntfy", "telegram"],
                   help="ntfy = text alerts (video stays on your computer); "
                        "telegram = also uploads the clip")

    d = sub.add_parser("doctor", help="check that everything is set up and working")
    d.add_argument("--robot", action="store_true", help="also test the robot connection")
    sub.add_parser("voice-test", help="test voice recognition on the robot's microphone")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    cmd = args.command or "run"

    if cmd == "run":
        from .runner import run_guard
        run_guard(robot=args.robot, camera=args.camera, voice=args.voice, headless=args.headless)
    elif cmd == "enroll":
        from .enroll import enroll
        name = args.name or input("Name to enroll: ")
        enroll(name, reset=args.reset)
    elif cmd == "people":
        from .faces import load_enrolled
        people = load_enrolled()
        for name, samples in people.items():
            print(f"{name}: {len(samples)} samples")
        if not people:
            print("Nobody enrolled yet. Run: reachy-guard enroll <name>")
    elif cmd == "forget":
        from .enroll import clean_name
        from .paths import enroll_dir
        path = enroll_dir() / f"{clean_name(args.name)}.npy"
        if not path.exists():
            sys.exit(f"No one named '{args.name}' is enrolled.")
        path.unlink()
        print(f"Deleted face data for '{args.name}'.")
    elif cmd == "notify":
        from . import notify_setup
        (notify_setup.setup_ntfy if args.service == "ntfy" else notify_setup.setup_telegram)()
    elif cmd == "doctor":
        from .diagnostics import doctor
        doctor(robot=args.robot)
    elif cmd == "voice-test":
        from .diagnostics import voice_test
        voice_test()


if __name__ == "__main__":
    main()
