"""
Diagnostic Test Script with Real-Time Feedback.
Shows live skeletal landmarks, detected pose, and Toggle/Hold scroll state.
"""

import os

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['GLOG_minloglevel'] = '3'

import cv2

from engine.camera import draw_status_overlay, open_fast_camera
from engine.gesture_detector import GestureDetector
from engine.scroller import ScrollController, ScrollMode


def test_camera():
    print("[*] Initializing fast camera test...")
    detector = GestureDetector()
    controller = ScrollController(mode=ScrollMode.TOGGLE)
    cap = open_fast_camera(0, width=640, height=480, fps=30)

    if not cap.isOpened():
        print("[-] Error: Could not access webcam. Please check if another app is using it.")
        detector.close()
        return

    print("[+] Camera connected!")
    print("[*] 2 Fingers (Peace)  -> Scroll DOWN (Toggle ON/OFF in Toggle mode)")
    print("[*] 1 Finger (Index)   -> Back-Scroll UP while held")
    print("[*] Open Palm          -> Stop auto-scrolling (Closed fist is ignored in Toggle mode)")
    print("[*] Press 'M' to switch Toggle/Hold mode, 'Q' to quit.")

    try:
        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                break

            confirmed, raw, preview = detector.detect_gesture(frame, draw_preview=True)
            action = controller.update(confirmed, raw)

            draw_status_overlay(preview, raw, action, controller.mode)
            cv2.putText(
                preview,
                "Press 'M' to switch mode | 'Q' to quit",
                (20, 460),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (220, 220, 220),
                1,
            )
            cv2.imshow("Gesture Scroller - Accuracy Test", preview)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord("m"):
                next_mode = ScrollMode.HOLD if controller.mode == ScrollMode.TOGGLE else ScrollMode.TOGGLE
                controller.set_mode(next_mode)
    finally:
        cap.release()
        detector.close()
        cv2.destroyAllWindows()
        print("[+] Test finished.")


if __name__ == "__main__":
    test_camera()
