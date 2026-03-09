import cv2
import numpy as np
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk

# -------------------------
# CAMERA DETECTION (Stable)
# -------------------------
def list_cameras():
    available = []
    for i in range(10):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                available.append(i)
        cap.release()
    return available

available_cameras = list_cameras()

if not available_cameras:
    print("No cameras detected!")
    exit()

# -------------------------
# GUI SETUP
# -------------------------
root = tk.Tk()
root.title("Hybrid Tracking System - Stable Version")
root.geometry("900x650")

selected_camera = tk.IntVar()
selected_camera.set(available_cameras[0])

recording = False
cap = None

# -------------------------
# CAMERA SWITCH
# -------------------------
def switch_camera(event=None):
    global cap
    if cap:
        cap.release()
    cam_index = selected_camera.get()
    cap = cv2.VideoCapture(cam_index, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 800)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 500)

# -------------------------
# RECORD CONTROL
# -------------------------
def start_recording():
    global recording
    recording = True

def stop_recording():
    global recording
    recording = False

# -------------------------
# VIDEO LOOP (NO THREADING)
# -------------------------
def update_frame():
    global cap

    if cap is None:
        switch_camera()

    ret, frame = cap.read()
    if ret:
        frame = cv2.resize(frame, (800, 500))

        if recording:
            cv2.putText(frame, "REC", (730, 40),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        1, (0,0,255), 3)

        cv2.putText(frame,
                    f"Camera: {selected_camera.get()}",
                    (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8, (255,255,255), 2)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        imgtk = ImageTk.PhotoImage(image=img)

        panel.imgtk = imgtk
        panel.config(image=imgtk)

    root.after(15, update_frame)   # ~60 FPS smooth refresh

# -------------------------
# UI ELEMENTS
# -------------------------
dropdown = ttk.Combobox(root,
                        values=available_cameras,
                        textvariable=selected_camera,
                        state="readonly")
dropdown.pack(pady=10)
dropdown.bind("<<ComboboxSelected>>", switch_camera)

btn_start = tk.Button(root,
                      text="Start Recording",
                      command=start_recording,
                      bg="green", fg="white",
                      width=20)
btn_start.pack(pady=5)

btn_stop = tk.Button(root,
                     text="Stop Recording",
                     command=stop_recording,
                     bg="red", fg="white",
                     width=20)
btn_stop.pack(pady=5)

panel = tk.Label(root)
panel.pack()

switch_camera()
update_frame()

root.mainloop()