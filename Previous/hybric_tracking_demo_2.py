import cv2
import numpy as np
import threading
import time
import csv

# =============================
# CONFIG
# =============================
CONFIDENCE_THRESHOLD = 0.5
DETECTION_INTERVAL = 90
FRAME_WIDTH = 640
FRAME_HEIGHT = 360

# =============================
# LOAD MODEL (CPU)
# =============================
net = cv2.dnn.readNetFromCaffe(
    "MobileNetSSD_deploy.prototxt",
    "MobileNetSSD_deploy.caffemodel"
)

net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

CLASSES = ["background", "aeroplane", "bicycle", "bird", "boat",
           "bottle", "bus", "car", "cat", "chair", "cow",
           "diningtable", "dog", "horse", "motorbike",
           "person", "pottedplant", "sheep", "sofa",
           "train", "tvmonitor"]

# =============================
# GLOBALS
# =============================
tracker = None
bbox_center = None
ai_status = "IDLE"
frame_count = 0
recording = False
video_writer = None
logger = None
log_file = None
detection_running = False

# =============================
# KALMAN FILTER
# =============================
kalman = cv2.KalmanFilter(4, 2)
kalman.measurementMatrix = np.array([[1,0,0,0],
                                     [0,1,0,0]], dtype=np.float32)
kalman.transitionMatrix = np.array([[1,0,1,0],
                                    [0,1,0,1],
                                    [0,0,1,0],
                                    [0,0,0,1]], dtype=np.float32)
kalman.processNoiseCov = np.eye(4, dtype=np.float32) * 0.03
kalman.measurementNoiseCov = np.eye(2, dtype=np.float32) * 0.5
kalman.errorCovPost = np.eye(4, dtype=np.float32)

# =============================
# AI DETECTION THREAD
# =============================
def run_detection(frame):
    global tracker, bbox_center, ai_status, detection_running

    detection_running = True
    ai_status = "DETECTING"

    small = cv2.resize(frame, (224, 224))
    blob = cv2.dnn.blobFromImage(small, 0.007843, (224,224), 127.5)

    net.setInput(blob)
    detections = net.forward()

    for i in range(detections.shape[2]):
        confidence = detections[0,0,i,2]
        idx = int(detections[0,0,i,1])

        if confidence > CONFIDENCE_THRESHOLD and CLASSES[idx] == "person":
            box = detections[0,0,i,3:7] * \
                  np.array([FRAME_WIDTH,FRAME_HEIGHT,
                            FRAME_WIDTH,FRAME_HEIGHT])
            (startX,startY,endX,endY) = box.astype("int")

            tracker = cv2.legacy.TrackerMOSSE_create()
            tracker.init(frame, (startX,startY,
                                 endX-startX,
                                 endY-startY))

            bbox_center = ((startX+endX)//2,
                           (startY+endY)//2)

            kalman.statePre = np.array([[bbox_center[0]],
                                        [bbox_center[1]],
                                        [0],[0]],
                                        dtype=np.float32)
            break

    ai_status = "TRACKING"
    detection_running = False

# =============================
# MAIN
# =============================
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)

prev_time = time.time()

print("Press R to record, S to stop, Q to quit")

while True:
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.resize(frame, (FRAME_WIDTH, FRAME_HEIGHT))
    display = frame.copy()

    # Run detection occasionally (async)
    if frame_count % DETECTION_INTERVAL == 0 and not detection_running:
        threading.Thread(target=run_detection,
                         args=(frame.copy(),)).start()

    # Tracker update
    if tracker:
        success, box = tracker.update(frame)
        if success:
            (x,y,w,h) = [int(v) for v in box]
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

    # FPS
    current_time = time.time()
    fps = 1 / (current_time - prev_time)
    prev_time = current_time

    cv2.putText(display, f"FPS: {int(fps)}",
                (10,25), cv2.FONT_HERSHEY_SIMPLEX,
                0.6,(0,255,255),2)

    cv2.putText(display, f"AI: {ai_status}",
                (10,50), cv2.FONT_HERSHEY_SIMPLEX,
                0.6,(255,0,255),2)

    # Crosshair
    h,w,_ = display.shape
    cv2.line(display,(w//2-15,h//2),
             (w//2+15,h//2),(0,255,0),1)
    cv2.line(display,(w//2,h//2-15),
             (w//2,h//2+15),(0,255,0),1)

    if recording:
        video_writer.write(display)

    cv2.imshow("Hybrid Tracking - High FPS", display)

    key = cv2.waitKey(1) & 0xFF

    if key == ord('r'):
        timestamp = int(time.time())
        video_writer = cv2.VideoWriter(
            f"record_{timestamp}.avi",
            cv2.VideoWriter_fourcc(*'XVID'),
            25.0,(FRAME_WIDTH,FRAME_HEIGHT))
        recording = True

    if key == ord('s') and recording:
        recording = False
        video_writer.release()

    if key == ord('q'):
        break

    frame_count += 1

cap.release()
cv2.destroyAllWindows()