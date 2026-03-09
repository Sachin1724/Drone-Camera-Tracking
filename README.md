# DJI-Style Drone Tracking Prototype

A sophisticated Python-based drone tracking prototype that simulates a DJI-style intelligent flight system. It uses a PC as the "Drone Brain", a local USB camera as the drone's gimbal, and your smartphone as the "Remote Controller".

## Features
- **Dual Video Pipeline**: Simultaneously streams an annotated, low-latency live preview over WiFi while recording a clean, high-resolution `.avi` video to disk.
- **Always-on AI Detection**: Uses YOLOv8 to automatically detect and highlight humans and animals with semi-transparent bounding boxes.
- **Smart Tracking Engine**: 
  - Uses a blazing-fast **MOSSE tracker** coupled with a **Kalman Filter** to keep the target locked smoothly, even if it moves erratically or is briefly occluded.
  - Automatically reacquires targets if connection is lost.
- **Draw-to-Select & Tap-to-Track**: You can tap on a detected object to lock on, or draw a custom bounding box on your phone's screen to track any custom object.
- **Mobile-Optimized Web UI**: Connects via WiFi, automatically forces landscape orientation, and provides real-time telemetry (signal strength, battery, detection count).
- **Simulated Flight Controls**: A 3-axis PID controller computes actual Yaw, Pitch, and Throttle telemetry to keep the tracked target centered in the frame.

## System Architecture
*   **Computer Vision (`tracker_engine.py`)**: Runs YOLOv8 for detection and OpenCV's MOSSE algorithm for high frame-rate tracking.
*   **Flight Logic (`pid_controller.py`)**: Uses a Proportional-Integral-Derivative (PID) algorithm to calculate the simulated drone movements.
*   **WebSockets (`stream_server.py`, `command_server.py`)**: Handles the asynchronous real-time video streaming and command reception from the mobile frontend.
*   **Camera & Recording (`camera_capture.py`, `recorder.py`)**: Manages the hardware camera interface and handles high-res background recording.

## Installation

### Prerequisites
- Python 3.8+
- A webcam (built-in or USB)

### 1. Setup Environment
```bash
# It is recommended to use a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```
*(Ensure `opencv-python`, `ultralytics`, `websockets`, and `numpy` are installed)*

## Usage

### 1. Start the Drone Brain
run the main core script on your PC:
```bash
python main.py
```
This will start the camera, initialize the AI models, and open the WebSocket servers for the streaming and command links.

### 2. Connect the Remote Controller
Open the `controller/index.html` file in your browser.
- **For desktop testing**: Just double click `index.html`.
- **For mobile testing**: Host the `controller` directory on a local web server (e.g., `python -m http.server 8000`), ensure your phone and PC are on the same WiFi, and navigate to your PC's IP address on your phone.

### 3. Controls
- **Tap to Track**: Tap once on any detected person or animal to lock the drone onto them.
- **Draw to Track**: Drag your finger/mouse across the video to draw a cyan selection box around any custom object (e.g., a car, a smartphone).
- **Stop Tracking**: Click/tap the "STOP" button.
- **Record**: Click/tap the red record button to start saving a high-quality video locally to the `/recordings` folder.
- **Switch Camera**: Press `C` on your PC keyboard or tap the "Switch Camera" button in the UI.

## Custom Wildlife Training
If you want to train the drone to recognize specific animals (e.g., for conservation or wildlife tracking), a standalone script is provided:
```bash
python train_wildlife.py
```
This script acts as a pipeline to pull datasets using the `wildlife-datasets` Python library, format them for YOLOv8, and run the Ultralytics training loop. You can modify the `dataset_name` inside the script to target specific species. Once trained, update the `config.py` to point `YOLO_MODEL` to your new `.pt` weights file.
