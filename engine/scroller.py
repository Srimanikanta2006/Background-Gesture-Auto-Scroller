"""
Ultra-Smooth & Slow Auto-Scroller Controller with Toggle/Hold Modes and Back-Scroll.
Uses native Win32 mouse_event(MOUSEEVENTF_WHEEL) on Windows for reliable, zero-overhead
scrolling across browsers, Electron apps (ChatGPT), PDFs, and multi-monitor setups.
"""

import ctypes
import os
import time
import pyautogui

from engine.gesture_detector import Gesture

MOUSEEVENTF_WHEEL = 0x0800
FAILSAFE_CORNER_PX = 2

if os.name == "nt":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.mouse_event.argtypes = [
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_size_t,
    ]
    _user32.mouse_event.restype = None
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.GetCursorPos.restype = wintypes.BOOL
else:
    _user32 = None


class ScrollAction:
    IDLE = "IDLE"
    DOWN = "DOWN"
    UP = "UP"


class ScrollMode:
    TOGGLE = "toggle"
    HOLD = "hold"


class ScreenScroller:
    # Presets configured for silky-smooth reading (small micro-pulses at high cadence)
    SPEED_CONFIGS = {
        "Ultra Slow (Reading Speed - Recommended)": {
            "amount": -3,
            "up_amount": 5,
            "interval": 0.08,
        },
        "Slow (Comfortable Reading)": {
            "amount": -6,
            "up_amount": 9,
            "interval": 0.06,
        },
        "Normal (Glide)": {
            "amount": -15,
            "up_amount": 20,
            "interval": 0.05,
        },
        "Fast": {
            "amount": -35,
            "up_amount": 42,
            "interval": 0.04,
        },
    }

    def __init__(
        self,
        default_preset="Ultra Slow (Reading Speed - Recommended)",
        failsafe_enabled=True,
    ):
        self.current_preset = default_preset
        cfg = self.SPEED_CONFIGS.get(
            default_preset,
            self.SPEED_CONFIGS["Ultra Slow (Reading Speed - Recommended)"],
        )
        self.scroll_amount = cfg["amount"]
        self.up_amount = cfg["up_amount"]
        self.scroll_interval = cfg["interval"]
        self.is_enabled = True
        self.failsafe_enabled = failsafe_enabled
        self.failsafe_triggered = False
        self.last_scroll_time = 0.0

    def set_speed(self, preset_name):
        if preset_name in self.SPEED_CONFIGS:
            cfg = self.SPEED_CONFIGS[preset_name]
            self.current_preset = preset_name
            self.scroll_amount = cfg["amount"]
            self.up_amount = cfg["up_amount"]
            self.scroll_interval = cfg["interval"]

    def toggle(self):
        self.is_enabled = not self.is_enabled
        if self.is_enabled:
            self.failsafe_triggered = False
        return self.is_enabled

    def _is_cursor_in_failsafe_corner(self):
        """
        Checks if cursor is parked in the top-left primary monitor corner (0..2, 0..2).
        Avoids false triggers on secondary monitors with negative/large coordinates.
        """
        if not self.failsafe_enabled or _user32 is None:
            return False

        pt = wintypes.POINT()
        if _user32.GetCursorPos(ctypes.byref(pt)):
            return 0 <= pt.x <= FAILSAFE_CORNER_PX and 0 <= pt.y <= FAILSAFE_CORNER_PX
        return False

    def _emit_wheel(self, delta):
        """Sends a native wheel delta event (negative = down, positive = up)."""
        if _user32 is not None:
            _user32.mouse_event(
                MOUSEEVENTF_WHEEL,
                0,
                0,
                ctypes.c_uint32(ctypes.c_int32(int(delta)).value).value,
                0,
            )
        else:
            pyautogui.scroll(int(delta))

    def trigger_scroll(self, direction=-1):
        """
        Dispatches a single micro scroll pulse if the pacing interval has elapsed.
        direction < 0 scrolls down; direction > 0 scrolls up (back-scroll).
        Returns True if a scroll event was emitted, False otherwise.
        """
        if not self.is_enabled or direction == 0:
            return False

        if self._is_cursor_in_failsafe_corner():
            self.is_enabled = False
            self.failsafe_triggered = True
            return False

        now = time.monotonic()
        if now - self.last_scroll_time < self.scroll_interval:
            return False

        delta = self.up_amount if direction > 0 else self.scroll_amount
        try:
            self._emit_wheel(delta)
            self.last_scroll_time = now
            return True
        except pyautogui.FailSafeException:
            self.is_enabled = False
            self.failsafe_triggered = True
            return False
        except (OSError, PermissionError):
            return False


class ScrollController:
    """
    Stateful gesture-to-scroll action controller supporting Toggle and Hold modes.
    """

    def __init__(
        self,
        mode=ScrollMode.TOGGLE,
        toggle_cooldown=1.0,
        max_latch_seconds=1800.0,
    ):
        self.mode = mode
        self.toggle_cooldown = toggle_cooldown
        self.max_latch_seconds = max_latch_seconds
        self.latched_down = False
        self._peace_released = True
        self._last_toggle_time = -10.0

    def set_mode(self, mode):
        if mode in (ScrollMode.TOGGLE, ScrollMode.HOLD):
            self.mode = mode
            self.reset()

    def reset(self):
        self.latched_down = False
        self._peace_released = True

    def update(self, confirmed_gesture, raw_gesture=None, now=None):
        """
        Determines the current ScrollAction (IDLE, DOWN, or UP) from gesture inputs.
        """
        if now is None:
            now = time.monotonic()
        if raw_gesture is None:
            raw_gesture = confirmed_gesture

        if self.mode == ScrollMode.HOLD:
            self.latched_down = False
            if confirmed_gesture == Gesture.TWO_FINGERS:
                return ScrollAction.DOWN
            if confirmed_gesture == Gesture.ONE_FINGER:
                return ScrollAction.UP
            return ScrollAction.IDLE

        # --- TOGGLE MODE ---
        if raw_gesture != Gesture.TWO_FINGERS:
            self._peace_released = True

        # Unattended safety timeout: auto-stop if latched continuously for max_latch_seconds
        if (
            self.latched_down
            and self.max_latch_seconds is not None
            and (now - self._last_toggle_time) >= self.max_latch_seconds
        ):
            self.latched_down = False

        # 1. Explicit Back-Scroll (1 Finger): scrolls up while held and clears down latch
        if confirmed_gesture == Gesture.ONE_FINGER:
            self.latched_down = False
            return ScrollAction.UP

        # 2. Explicit Stop (Only Open Palm stops latched auto-scroll; closed fist is ignored)
        if confirmed_gesture == Gesture.OPEN_PALM:
            self.latched_down = False
            return ScrollAction.IDLE

        # 3. Toggle Down-Scroll (2 Fingers edge-triggered with cooldown)
        if confirmed_gesture == Gesture.TWO_FINGERS:
            if self._peace_released and (now - self._last_toggle_time) >= self.toggle_cooldown:
                self.latched_down = not self.latched_down
                self._last_toggle_time = now
                self._peace_released = False

        return ScrollAction.DOWN if self.latched_down else ScrollAction.IDLE
