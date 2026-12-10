"""
Invisible Background Gesture Scroller with System Tray Controller.
Runs quietly in the background without any visible terminal or camera window.
100% Offline & Private: No camera images or telemetry are ever stored or transmitted.
"""

import os

# Suppress C++ TensorFlow and MediaPipe stderr logs
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['GLOG_minloglevel'] = '3'

import atexit
import ctypes
import sys
import threading
import time
import cv2
import pyautogui
import pystray
from PIL import Image, ImageDraw

from engine.camera import draw_status_overlay, open_fast_camera
from engine.gesture_detector import GestureDetector
from engine.scroller import ScreenScroller, ScrollAction, ScrollController, ScrollMode

# Enable PyAutoGUI safety fail-safe (moving cursor to any screen corner halts actions)
pyautogui.FAILSAFE = True

PREVIEW_WINDOW_NAME = "Gesture Scroller - Camera Test"
TARGET_FRAME_PERIOD = 1.0 / 30.0


def acquire_single_instance_mutex():
    """
    Ensures only a single instance of Gesture Scroller runs at any time.
    Uses native Windows named mutex.
    """
    mutex_name = "Local\\BackgroundGestureScrollerSingleInstanceMutex"
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, mutex_name)
    last_error = kernel32.GetLastError()
    error_already_exists = 183
    if last_error == error_already_exists:
        if mutex:
            kernel32.CloseHandle(mutex)
        sys.exit(0)
    return mutex


def release_mutex(mutex_handle):
    if mutex_handle:
        try:
            ctypes.windll.kernel32.CloseHandle(mutex_handle)
        except Exception:
            pass


class BackgroundGestureApp:
    def __init__(self, mutex_handle=None):
        self._lock = threading.Lock()
        self.mutex_handle = mutex_handle
        self.detector = GestureDetector()
        self.scroller = ScreenScroller(default_preset="Ultra Slow (Reading Speed - Recommended)")
        self.controller = ScrollController(mode=ScrollMode.TOGGLE)

        self.running = True
        self.is_active = True
        self.show_preview = False
        self._preview_window_open = False

        self.cap = None
        self.tray_icon = None
        self.worker_thread = None

        atexit.register(self.cleanup)

    def create_icon_image(self, active=True):
        """Generates a dynamic 64x64 system tray icon."""
        width = 64
        height = 64
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)

        bg_color = (30, 41, 59) if active else (71, 85, 105)
        draw.ellipse((4, 4, 60, 60), fill=bg_color)

        finger_color = (56, 189, 248) if active else (148, 163, 184)
        draw.rounded_rectangle((22, 14, 30, 44), radius=4, fill=finger_color)
        draw.rounded_rectangle((34, 14, 42, 44), radius=4, fill=finger_color)

        indicator_color = (34, 197, 94) if active else (239, 68, 68)
        draw.ellipse((44, 44, 58, 58), fill=indicator_color)

        return image

    def _close_preview_window(self):
        if self._preview_window_open:
            try:
                cv2.destroyWindow(PREVIEW_WINDOW_NAME)
            except cv2.error:
                cv2.destroyAllWindows()
            self._preview_window_open = False

    def _release_camera(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def camera_loop(self):
        """Background worker capturing webcam frames with minimal latency."""
        camera_failures = 0

        while self.running:
            loop_start = time.monotonic()

            with self._lock:
                active = self.is_active
                want_preview = self.show_preview

            if not active:
                self._close_preview_window()
                time.sleep(0.1)
                continue

            if self.cap is None or not self.cap.isOpened():
                self.cap = open_fast_camera(0, width=640, height=480, fps=30)
                if not self.cap.isOpened():
                    self._release_camera()
                    camera_failures += 1
                    time.sleep(min(2.0, 0.5 * camera_failures))
                    continue
                camera_failures = 0

            success, frame = self.cap.read()
            if not success or frame is None:
                camera_failures += 1
                if camera_failures > 5:
                    self._release_camera()
                time.sleep(0.05)
                continue
            camera_failures = 0

            confirmed, raw, annotated_frame = self.detector.detect_gesture(
                frame, draw_preview=want_preview
            )

            with self._lock:
                action = self.controller.update(confirmed, raw)
                current_mode = self.controller.mode

            if action == ScrollAction.DOWN:
                self.scroller.trigger_scroll(direction=-1)
            elif action == ScrollAction.UP:
                self.scroller.trigger_scroll(direction=1)

            if self.scroller.failsafe_triggered:
                with self._lock:
                    self.is_active = False
                    self.controller.reset()
                if self.tray_icon is not None:
                    self.tray_icon.icon = self.create_icon_image(False)
                self._close_preview_window()
                time.sleep(0.2)
                continue

            # All OpenCV HighGUI window operations stay strictly on this worker thread
            if want_preview and annotated_frame is not None:
                draw_status_overlay(annotated_frame, raw, action, current_mode)
                cv2.putText(
                    annotated_frame,
                    "Press 'Q' to close test view",
                    (20, 460),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (200, 200, 200),
                    1,
                )
                cv2.imshow(PREVIEW_WINDOW_NAME, annotated_frame)
                self._preview_window_open = True
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q") or cv2.getWindowProperty(PREVIEW_WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                    with self._lock:
                        self.show_preview = False
                    self._close_preview_window()
            elif self._preview_window_open:
                self._close_preview_window()

            # Adaptive pacing: no extra sleep if camera already paced the loop
            elapsed = time.monotonic() - loop_start
            remaining = TARGET_FRAME_PERIOD - elapsed
            if remaining > 0.001:
                time.sleep(remaining)

        self._close_preview_window()
        self._release_camera()

    def toggle_active(self, icon, item):
        with self._lock:
            self.is_active = not self.is_active
            self.scroller.is_enabled = self.is_active
            if self.is_active:
                self.scroller.failsafe_triggered = False
            self.controller.reset()
            active = self.is_active
        icon.icon = self.create_icon_image(active)

    def set_mode(self, mode):
        def handler(icon, item):
            with self._lock:
                self.controller.set_mode(mode)
        return handler

    def set_speed(self, speed_name):
        def handler(icon, item):
            with self._lock:
                self.scroller.set_speed(speed_name)
        return handler

    def toggle_preview(self, icon, item):
        with self._lock:
            self.show_preview = not self.show_preview

    def cleanup(self):
        """Releases camera, detector, OpenCV windows, and mutex handle cleanly."""
        self.running = False
        self._release_camera()
        try:
            self.detector.close()
        except Exception:
            pass
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        release_mutex(self.mutex_handle)
        self.mutex_handle = None

    def exit_app(self, icon, item):
        self.running = False
        if icon:
            icon.stop()

    def build_menu(self):
        mode_items = [
            pystray.MenuItem(
                "Toggle Mode (Flash 2 Fingers = Auto-Scroll)",
                self.set_mode(ScrollMode.TOGGLE),
                checked=lambda item: self.controller.mode == ScrollMode.TOGGLE,
                radio=True,
            ),
            pystray.MenuItem(
                "Hold Mode (Scroll Only While Held)",
                self.set_mode(ScrollMode.HOLD),
                checked=lambda item: self.controller.mode == ScrollMode.HOLD,
                radio=True,
            ),
        ]

        speed_items = [
            pystray.MenuItem(
                name,
                self.set_speed(name),
                checked=lambda item, n=name: self.scroller.current_preset == n,
                radio=True,
            )
            for name in ScreenScroller.SPEED_CONFIGS.keys()
        ]

        return pystray.Menu(
            pystray.MenuItem(
                lambda text: "Pause Detection" if self.is_active else "Resume Detection",
                self.toggle_active,
            ),
            pystray.MenuItem("Control Mode", pystray.Menu(*mode_items)),
            pystray.MenuItem("Scroll Speed", pystray.Menu(*speed_items)),
            pystray.MenuItem(
                lambda text: "Hide Camera Test" if self.show_preview else "Show Camera Test (Preview)",
                self.toggle_preview,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit Gesture Scroller", self.exit_app),
        )

    def run(self):
        self.worker_thread = threading.Thread(target=self.camera_loop, daemon=True)
        self.worker_thread.start()

        initial_image = self.create_icon_image(active=True)
        self.tray_icon = pystray.Icon(
            "GestureScroller",
            initial_image,
            "Gesture Auto-Scroller (2 Fingers Down / 1 Finger Up)",
            menu=self.build_menu(),
        )
        try:
            self.tray_icon.run()
        finally:
            self.running = False
            if self.worker_thread and self.worker_thread.is_alive():
                self.worker_thread.join(timeout=2.0)
            self.cleanup()


if __name__ == "__main__":
    instance_mutex = acquire_single_instance_mutex()
    app = BackgroundGestureApp(mutex_handle=instance_mutex)
    app.run()
