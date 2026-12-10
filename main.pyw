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
import pystray
from PIL import Image, ImageDraw

from engine.camera import draw_status_overlay, open_fast_camera
from engine.gesture_detector import GestureDetector
from engine.scroller import ScreenScroller, ScrollAction, ScrollController, ScrollMode

PREVIEW_WINDOW_NAME = "Gesture Scroller - Camera Test"
ACTIVE_FRAME_PERIOD = 1.0 / 25.0
IDLE_POLL_SLEEP = 0.18  # ~5.5 FPS when no hand is present -> minimal CPU load
HAND_ACTIVE_WINDOW = 1.5  # Stay in fast tracking mode for 1.5s after hand leaves

if os.name == "nt":
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:
    _kernel32 = None


def acquire_single_instance_mutex():
    """
    Ensures only a single instance of Gesture Scroller runs at any time.
    Uses native Windows named mutex with proper 64-bit HANDLE typing.
    """
    if _kernel32 is None:
        return None

    mutex_name = "Local\\BackgroundGestureScrollerSingleInstanceMutex"
    mutex = _kernel32.CreateMutexW(None, False, mutex_name)
    last_error = ctypes.get_last_error()
    error_already_exists = 183
    if last_error == error_already_exists:
        if mutex:
            _kernel32.CloseHandle(mutex)
        sys.exit(0)
    return mutex


def release_mutex(mutex_handle):
    if mutex_handle and _kernel32 is not None:
        try:
            _kernel32.CloseHandle(mutex_handle)
        except Exception:
            pass


class BackgroundGestureApp:
    def __init__(self, mutex_handle=None):
        self._lock = threading.Lock()
        self._cleanup_lock = threading.Lock()
        self._scroll_wake = threading.Event()
        self.mutex_handle = mutex_handle

        self.detector = GestureDetector()
        self.scroller = ScreenScroller(default_preset="Ultra Slow (Reading Speed - Recommended)")
        self.controller = ScrollController(mode=ScrollMode.TOGGLE)

        self.running = True
        self.is_active = True
        self.show_preview = False
        self.current_action = ScrollAction.IDLE
        self._preview_window_open = False
        self._last_icon_state = None
        self._detector_closed = False

        self.cap = None
        self.tray_icon = None
        self.camera_thread = None
        self.scroll_thread = None

        atexit.register(self.cleanup)

    def create_icon_image(self, active=True, scrolling=False):
        """Generates a dynamic 64x64 system tray icon."""
        width = 64
        height = 64
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)

        if not active:
            bg_color = (71, 85, 105)
            finger_color = (148, 163, 184)
            indicator_color = (239, 68, 68)  # Red: paused
        elif scrolling:
            bg_color = (20, 83, 45)
            finger_color = (74, 222, 128)    # Bright green: scrolling active
            indicator_color = (34, 197, 94)
        else:
            bg_color = (30, 41, 59)
            finger_color = (56, 189, 248)    # Sky blue: ready / listening
            indicator_color = (34, 197, 94)

        draw.ellipse((4, 4, 60, 60), fill=bg_color)
        draw.rounded_rectangle((22, 14, 30, 44), radius=4, fill=finger_color)
        draw.rounded_rectangle((34, 14, 42, 44), radius=4, fill=finger_color)
        draw.ellipse((44, 44, 58, 58), fill=indicator_color)

        return image

    def _sync_tray_icon(self, active, scrolling):
        state = (active, scrolling)
        if state != self._last_icon_state and self.tray_icon is not None:
            self._last_icon_state = state
            try:
                self.tray_icon.icon = self.create_icon_image(active=active, scrolling=scrolling)
            except Exception:
                pass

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

    def _close_detector(self):
        if not self._detector_closed:
            try:
                self.detector.close()
            except Exception:
                pass
            self._detector_closed = True

    def scroll_loop(self):
        """Dedicated low-overhead scroll ticker decoupled from webcam frame rate."""
        while self.running:
            with self._lock:
                active = self.is_active
                action = self.current_action

            if not active or action == ScrollAction.IDLE:
                self._scroll_wake.clear()
                self._scroll_wake.wait(timeout=0.5)
                continue

            direction = -1 if action == ScrollAction.DOWN else 1
            self.scroller.trigger_scroll(direction=direction)

            if self.scroller.failsafe_triggered:
                with self._lock:
                    self.is_active = False
                    self.current_action = ScrollAction.IDLE
                    self.controller.reset()
                self._sync_tray_icon(active=False, scrolling=False)
                continue

            time.sleep(0.01)

    def camera_loop(self):
        """Background worker with adaptive idle polling for low background CPU load."""
        camera_failures = 0
        last_hand_seen = 0.0

        try:
            while self.running:
                loop_start = time.monotonic()

                with self._lock:
                    active = self.is_active
                    want_preview = self.show_preview

                if not active:
                    self._close_preview_window()
                    self._release_camera()  # Free camera & LED completely while paused!
                    time.sleep(0.25)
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

                now = time.monotonic()
                if self.detector.hand_present:
                    last_hand_seen = now

                with self._lock:
                    if not self.is_active:
                        continue
                    action = self.controller.update(confirmed, raw, now=now)
                    self.current_action = action
                    current_mode = self.controller.mode

                if action != ScrollAction.IDLE:
                    self._scroll_wake.set()

                self._sync_tray_icon(active=True, scrolling=(action != ScrollAction.IDLE))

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

                # Adaptive power saving: poll slowly when no hand is visible, fast when active
                if want_preview or (now - last_hand_seen) <= HAND_ACTIVE_WINDOW:
                    elapsed = time.monotonic() - loop_start
                    remaining = ACTIVE_FRAME_PERIOD - elapsed
                    if remaining > 0.001:
                        time.sleep(remaining)
                else:
                    time.sleep(IDLE_POLL_SLEEP)
        finally:
            self._close_preview_window()
            self._release_camera()
            self._close_detector()

    def _get_active(self):
        with self._lock:
            return self.is_active

    def _get_mode(self):
        with self._lock:
            return self.controller.mode

    def _get_preset(self):
        with self._lock:
            return self.scroller.current_preset

    def _get_preview(self):
        with self._lock:
            return self.show_preview

    def toggle_active(self, icon, item):
        with self._lock:
            self.is_active = not self.is_active
            self.scroller.is_enabled = self.is_active
            if self.is_active:
                self.scroller.failsafe_triggered = False
            self.controller.reset()
            self.current_action = ScrollAction.IDLE
            active = self.is_active
        self._scroll_wake.set()
        self._sync_tray_icon(active=active, scrolling=False)

    def set_mode(self, mode):
        def handler(icon, item):
            with self._lock:
                self.controller.set_mode(mode)
                self.current_action = ScrollAction.IDLE
                active = self.is_active
            self._sync_tray_icon(active=active, scrolling=False)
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
        """Releases resources cleanly without racing an active camera thread."""
        with self._cleanup_lock:
            self.running = False
            self._scroll_wake.set()

            cam_running = self.camera_thread is not None and self.camera_thread.is_alive()
            if not cam_running:
                self._release_camera()
                self._close_detector()
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass

            release_mutex(self.mutex_handle)
            self.mutex_handle = None

    def exit_app(self, icon, item):
        self.running = False
        self._scroll_wake.set()
        if icon:
            icon.stop()

    def build_menu(self):
        mode_items = [
            pystray.MenuItem(
                "Toggle Mode (Flash 2 Fingers = Auto-Scroll)",
                self.set_mode(ScrollMode.TOGGLE),
                checked=lambda item: self._get_mode() == ScrollMode.TOGGLE,
                radio=True,
            ),
            pystray.MenuItem(
                "Hold Mode (Scroll Only While Held)",
                self.set_mode(ScrollMode.HOLD),
                checked=lambda item: self._get_mode() == ScrollMode.HOLD,
                radio=True,
            ),
        ]

        speed_items = [
            pystray.MenuItem(
                name,
                self.set_speed(name),
                checked=lambda item, n=name: self._get_preset() == n,
                radio=True,
            )
            for name in ScreenScroller.SPEED_CONFIGS.keys()
        ]

        return pystray.Menu(
            pystray.MenuItem(
                lambda text: "Pause Detection" if self._get_active() else "Resume Detection",
                self.toggle_active,
            ),
            pystray.MenuItem("Control Mode", pystray.Menu(*mode_items)),
            pystray.MenuItem("Scroll Speed", pystray.Menu(*speed_items)),
            pystray.MenuItem(
                lambda text: "Hide Camera Test" if self._get_preview() else "Show Camera Test (Preview)",
                self.toggle_preview,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit Gesture Scroller", self.exit_app),
        )

    def run(self):
        self.camera_thread = threading.Thread(target=self.camera_loop, daemon=True)
        self.scroll_thread = threading.Thread(target=self.scroll_loop, daemon=True)
        self.camera_thread.start()
        self.scroll_thread.start()

        initial_image = self.create_icon_image(active=True, scrolling=False)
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
            self._scroll_wake.set()
            if self.camera_thread and self.camera_thread.is_alive():
                self.camera_thread.join(timeout=2.0)
            if self.scroll_thread and self.scroll_thread.is_alive():
                self.scroll_thread.join(timeout=2.0)
            self.cleanup()


if __name__ == "__main__":
    instance_mutex = acquire_single_instance_mutex()
    app = BackgroundGestureApp(mutex_handle=instance_mutex)
    app.run()
