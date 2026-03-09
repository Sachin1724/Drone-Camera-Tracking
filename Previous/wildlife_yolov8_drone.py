import cv2
import numpy as np
import threading
import time
from ultralytics import YOLO
from wildlife_id_utils import WildlifeIdentifier

# =============================
# CONFIG
# =============================
FRAME_WIDTH = 640
FRAME_HEIGHT = 360
DETECTION_INTERVAL = 60
MAX_CAMERAS = 5

TARGET_CLASSES = [
    "person", "dog", "cat", "bird",
    "cow", "horse", "sheep"
]

# =============================
# LOAD MODELS
# =============================
model = YOLO("yolov8n.pt")
id_model = WildlifeIdentifier(model_name='megadescriptor_small')

# =============================
# SAFE MOSSE TRACKER CREATOR
# =============================
def create_mosse_tracker():
    # Newer OpenCV
    if hasattr(cv2, "legacy"):
        if hasattr(cv2.legacy, "TrackerMOSSE_create"):
            return cv2.legacy.TrackerMOSSE_create()
    # Older OpenCV
    if hasattr(cv2, "TrackerMOSSE_create"):
        return cv2.TrackerMOSSE_create()
    # Fallback to KCF if MOSSE unavailable
    if hasattr(cv2, "legacy"):
        if hasattr(cv2.legacy, "TrackerKCF_create"):
            return cv2.legacy.TrackerKCF_create()
    if hasattr(cv2, "TrackerKCF_create"):
        return cv2.TrackerKCF_create()
    raise Exception("No compatible tracker found. Install opencv-contrib-python.")

# =============================
# CAMERA DETECTION
# =============================
def list_cameras():
    cams = []
    for i in range(MAX_CAMERAS):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                cams.append(i)
        cap.release()
    return cams

available_cams = list_cameras()
print("Available Cameras:", available_cams)

if not available_cams:
    print("No cameras found.")
    exit()

current_cam = available_cams[0]
cap = cv2.VideoCapture(current_cam)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)

# =============================
# GLOBALS
# =============================
tracker = None
bbox_center = None
target_label = None
ai_confidence = 0
target_id = "UNKNOWN"
frame_count = 0
detection_running = False
ai_status = "IDLE"

# =============================
# KALMAN FILTER
# =============================
kalman = cv2.KalmanFilter(4, 2)
kalman.measurementMatrix = np.array([[1,0,0,0],
                                     [0,1,0,0]], np.float32)
kalman.transitionMatrix = np.array([[1,0,1,0],
                                    [0,1,0,1],
                                    [0,0,1,0],
                                    [0,0,0,1]], np.float32)
kalman.processNoiseCov = np.eye(4, dtype=np.float32) * 0.03
kalman.measurementNoiseCov = np.eye(2, dtype=np.float32) * 0.5
kalman.errorCovPost = np.eye(4, dtype=np.float32)

# =============================
# ASYNC DETECTION
# =============================
def run_detection(frame):
    global tracker, bbox_center, target_label, target_id
    global ai_confidence, detection_running, ai_status

    detection_running = True
    ai_status = "DETECTING"

    results = model(frame, verbose=False)[0]

    best_conf = 0
    best_box = None
    best_label = None

    for box in results.boxes:
        cls_id = int(box.cls[0])
        label = model.names[cls_id]
        conf = float(box.conf[0])

        if label in TARGET_CLASSES and conf > best_conf:
            best_conf = conf
            best_box = box.xyxy[0].cpu().numpy()
            best_label = label

    if best_box is not None:
        x1, y1, x2, y2 = map(int, best_box)

        tracker = create_mosse_tracker()
        tracker.init(frame, (x1, y1, x2-x1, y2-y1))

        bbox_center = ((x1+x2)//2, (y1+y2)//2)

        kalman.statePre = np.array([[bbox_center[0]],
                                    [bbox_center[1]],
                                    [0],[0]],
                                    dtype=np.float32)

        target_label = best_label
        ai_confidence = round(best_conf * 100, 1)

        # Wildlife Individual ID Identification
        if id_model.is_ready:
            ai_status = "IDENTIFYING"
            feats = id_model.extract_features(frame, (x1, y1, x2, y2))
            target_id = id_model.get_id_hash(feats)
        else:
            target_id = "N/A"

    ai_status = "TRACKING"
    detection_running = False

# =============================
# CAMERA SWITCH
# =============================
def switch_camera(index):
    global cap, tracker, bbox_center
    cap.release()
    cap = cv2.VideoCapture(index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
    tracker = None
    bbox_center = None
    print(f"Switched to Camera {index}")

# =============================
# MAIN LOOP
# =============================
prev_time = time.time()

print("Press 0-4 to switch cameras | Q to quit")

while True:
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.resize(frame, (FRAME_WIDTH, FRAME_HEIGHT))
    display = frame.copy()

    # Run detection periodically
    if frame_count % DETECTION_INTERVAL == 0 and not detection_running:
        threading.Thread(target=run_detection,
                         args=(frame.copy(),)).start()

    # Tracker update
    if tracker:
        success, box = tracker.update(frame)
        if success:
            x,y,w,h = [int(v) for v in box]
            bbox_center = (x+w//2, y+h//2)

    # Kalman smoothing
    if bbox_center:
        measurement = np.array([[bbox_center[0]],
                                [bbox_center[1]]],
                                dtype=np.float32)

        kalman.correct(measurement)
        prediction = kalman.predict()

        px = int(prediction[0][0])
        py = int(prediction[1][0])

        cv2.circle(display, (px,py), 18, (0,255,0), 2)
        cv2.putText(display,
                    f"{target_label} ({target_id}) {ai_confidence}%",
                    (px-40, py-25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,(0,255,0),2)

    # FPS
    current_time = time.time()
    fps = 1 / (current_time - prev_time)
    prev_time = current_time

    cv2.putText(display, f"FPS: {int(fps)}",
                (10,20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,(0,255,255),2)

    cv2.putText(display, f"AI: {ai_status}",
                (10,40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,(255,0,255),2)

    cv2.putText(display, f"Camera: {current_cam}",
                (10,60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,(255,255,255),2)

    cv2.imshow("YOLOv8 Wildlife Drone System", display)

    key = cv2.waitKey(1) & 0xFF

    # Camera switching
    if key in [ord(str(i)) for i in available_cams]:
        new_cam = int(chr(key))
        if new_cam in available_cams:
            current_cam = new_cam
            switch_camera(current_cam)

    if key == ord('q'):
        break

    frame_count += 1

cap.release()
cv2.destroyAllWindows()