# reachy-guard

A face-recognition security guard for the [Reachy Mini](https://github.com/pollen-robotics/reachy_mini) robot (or any webcam).
It watches the camera, recognises people you have enrolled, and when an **unknown** face
shows up it records a short clip (with pre-roll), notifies you, and can steer the robot's head toward the visitor. Optional offline voice commands via Vosk.

Everything runs locally: face detection (YuNet) and recognition (SFace) use OpenCV, and clips never leave your machine. Alerts sent to your phone are text only.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then fill in your own values
```

### Models (not included in the repo)

Download into `models/`:

- `face_detection_yunet_2023mar.onnx`, `face_recognition_sface_2021dec.onnx` from the [OpenCV Zoo](https://github.com/opencv/opencv_zoo)
- `vosk-model-small-en-us-0.15` from [alphacephei.com/vosk/models](https://alphacephei.com/vosk/models), extracted to `models/vosk_extract/`

### Notifications (optional)

- `python ntfy_setup.py` creates a private random ntfy topic and sends a test alert.
- `python telegram_setup.py` helps configure a Telegram bot (token from @BotFather).

## Usage

| Script | Purpose |
|---|---|
| `01_smoke_test.py` | Check camera / setup |
| `02_detect_faces.py` | Face detection demo |
| `03_enroll.py` | Enroll an allowed person |
| `04_recognize.py` | Live recognition demo |
| `05_guard.py` | Webcam guard mode with alerts |
| `06_robot_guard.py` | Guard mode on Reachy Mini |
| `07_voice_guard.py` | Guard mode with voice commands |

## Privacy

Enrolled face embeddings (`enrolled/`), recorded clips (`alerts/`) and `.env` are git-ignored. Don't commit them.
