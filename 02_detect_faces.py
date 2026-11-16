"""Step 2: face DETECTION from your laptop webcam.

Detection answers "is there a face, and where?" - not "whose face?" (that's step 3).
Press q in the video window to quit.
"""
import sys
import cv2

MODEL = "models/face_detection_yunet_2023mar.onnx"
CAMERA_INDEX = 0          # 0 = default camera. Try 1 if you get the wrong one.
SCORE_THRESHOLD = 0.7     # confidence needed to count as a face (0..1)

# The detector needs to know the frame size up front.
detector = cv2.FaceDetectorYN.create(MODEL, "", (320, 320), SCORE_THRESHOLD)

cap = cv2.VideoCapture(CAMERA_INDEX)
if not cap.isOpened():
    sys.exit("Could not open the webcam. On macOS, allow camera access for your "
             "terminal in System Settings > Privacy & Security > Camera.")

while True:
    ok, frame = cap.read()
    if not ok:
        break

    h, w = frame.shape[:2]
    detector.setInputSize((w, h))
    _, faces = detector.detect(frame)   # faces is None, or one row per face

    if faces is not None:
        for face in faces:
            x, y, bw, bh = face[:4].astype(int)   # box: left, top, width, height
            score = face[-1]                      # confidence
            cv2.rectangle(frame, (x, y), (x + bw, y + bh), (0, 255, 0), 2)
            cv2.putText(frame, f"face {score:.2f}", (x, max(y - 8, 15)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    count = 0 if faces is None else len(faces)
    cv2.putText(frame, f"faces: {count}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.imshow("Face detection (q to quit)", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
