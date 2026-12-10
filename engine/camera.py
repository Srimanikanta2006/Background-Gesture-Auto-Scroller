"""
Shared low-latency camera opener and preview overlay helpers.
"""

import os
import cv2

from engine.gesture_detector import Gesture
from engine.scroller import ScrollAction


def open_fast_camera(index=0, width=640, height=480, fps=30):
    """
    Opens the webcam with minimal latency.
    On Windows, prefers DirectShow (CAP_DSHOW) to avoid slow MSMF initialization
    and multi-frame buffering lag, falling back to default backend if needed.
    """
    cap = None
    if os.name == "nt":
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            cap = None

    if cap is None:
        cap = cv2.VideoCapture(index)

    if cap.isOpened():
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)

    return cap


def draw_status_overlay(frame, raw_gesture, action, mode):
    """Draws compact real-time gesture & scroll status badge onto preview frame."""
    if frame is None:
        return frame

    if action == ScrollAction.DOWN:
        label = f"[{mode.upper()}] 2 Fingers -> SCROLLING DOWN"
        color = (0, 255, 0)
    elif action == ScrollAction.UP:
        label = f"[{mode.upper()}] 1 Finger -> BACK-SCROLL UP"
        color = (255, 215, 0)
    elif raw_gesture == Gesture.OPEN_PALM:
        label = f"[{mode.upper()}] Open Palm -> STOPPED"
        color = (0, 165, 255)
    elif raw_gesture == Gesture.CLOSED_FIST:
        label = f"[{mode.upper()}] Closed Fist -> IDLE"
        color = (148, 163, 184)
    elif raw_gesture == Gesture.OTHER:
        label = f"[{mode.upper()}] Adjust Hand -> IDLE"
        color = (0, 165, 255)
    else:
        label = f"[{mode.upper()}] No Hand -> IDLE"
        color = (180, 180, 180)

    cv2.rectangle(frame, (10, 10), (620, 52), (20, 20, 20), -1)
    cv2.putText(frame, label, (20, 39), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    return frame
