# reachy-guard

A face-recognition security guard for the [Reachy Mini](https://github.com/pollen-robotics/reachy_mini) robot, or just a plain webcam.
It recognises the people you enroll, and when an **unknown** face shows up it records a short clip (with a few seconds of pre-roll), alerts you, and, if you have a robot, turns its head to follow the visitor.

Everything runs locally. Face detection (YuNet) and recognition (SFace) run through OpenCV, and clips never leave your computer unless you opt in to Telegram.

## Install and run

```bash
pipx install reachy-guard
reachy-guard
```

That's it. On first run it downloads the face models (~40 MB, checksum-verified), asks for your name, walks you through enrolling your face with the webcam, and starts guarding. No config files.

> No `pipx`? `pip install reachy-guard` works too (ideally inside a virtualenv), or run it without installing: `uvx reachy-guard`.
> To install straight from GitHub: `pipx install git+https://github.com/Ritesh-sudo/reachy-guard`.

### With a Reachy Mini robot and/or voice control

```bash
pipx install "reachy-guard[robot]"          # robot head tracking
pipx install "reachy-guard[robot,voice]"    # + voice arming (offline, Vosk)

reachy-guard run --robot                    # robot camera, head follows unknown faces
reachy-guard run --robot --camera webcam    # simulator demo using your laptop webcam
reachy-guard run --voice                    # say "Reachy, secure my room" / "Reachy, I am here"
```

The Reachy Mini daemon must already be running (simulator or real robot). Add `--headless` when running over SSH / on the robot.

Voice policy: anyone can arm the guard, but **disarming requires your face to be seen too**, since voice alone doesn't prove who is speaking. A rejected disarm sends you an alert.

## Commands

| Command | What it does |
|---|---|
| `reachy-guard` / `reachy-guard run` | Start guarding (first run guides you through setup) |
| `reachy-guard enroll [name]` | Add an allowed person (run again to add more samples, `--reset` to start over) |
| `reachy-guard people` / `forget <name>` | List or delete enrolled face data |
| `reachy-guard notify ntfy` | Phone alerts via [ntfy](https://ntfy.sh): text only, video stays on your computer |
| `reachy-guard notify telegram` | Telegram alerts (**uploads the video clip** to Telegram) |
| `reachy-guard doctor [--robot]` | Check models, webcam, enrollment, robot connection |
| `reachy-guard voice-test` | Test voice recognition on the robot's microphone |

On macOS the first run will ask for camera (and, for voice, microphone) permission for your terminal.

## Where files live

Per-user OS folders (via `platformdirs`); `reachy-guard doctor` prints the exact paths. Set `REACHY_GUARD_HOME` to keep everything in one folder, and `CLIP_DIR` to store clips elsewhere.

- **Enrolled faces**: numeric embeddings, not photos. Still biometric data, so the folder is owner-only (`0700`). Delete with `reachy-guard forget <name>`.
- **Clips**: `alerts/`. Old clips are auto-deleted.
- **Secrets** (ntfy topic, Telegram token): a settings file readable only by you. Never commit it.

## Development

```bash
git clone https://github.com/Ritesh-sudo/reachy-guard && cd reachy-guard
pip install -e ".[dev,voice]"
pytest
```

## Credits

Models: [YuNet](https://github.com/opencv/opencv_zoo) and SFace from the OpenCV Zoo; speech recognition by [Vosk](https://alphacephei.com/vosk/).

## License

MIT. See [LICENSE](LICENSE).
