"""
Ultra-Smooth & Slow Auto-Scroller Controller with Toggle/Hold Modes and Back-Scroll.
Sends gentle, micro-step scroll pulses tailored for comfortable reading.
"""

import time
import pyautogui

from engine.gesture_detector import Gesture

# Set minimal internal pause in pyautogui for fluid action
pyautogui.PAUSE = 0.005


class ScrollAction:
    IDLE = "IDLE"
    DOWN = "DOWN"
    UP = "UP"


class ScrollMode:
    TOGGLE = "toggle"
    HOLD = "hold"


class ScreenScroller:
    # Presets configured for reading comfort (negative values scroll down, positive scroll up)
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

    def __init__(self, default_preset="Ultra Slow (Reading Speed - Recommended)"):
        self.current_preset = default_preset
        cfg = self.SPEED_CONFIGS.get(
            default_preset,
            self.SPEED_CONFIGS["Ultra Slow (Reading Speed - Recommended)"],
        )
        self.scroll_amount = cfg["amount"]
        self.up_amount = cfg["up_amount"]
        self.scroll_interval = cfg["interval"]
        self.is_enabled = True
        self.last_scroll_time = 0.0
        self.failsafe_triggered = False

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

    def trigger_scroll(self, direction=-1):
        """
        Dispatches a single micro scroll pulse if the pacing interval has elapsed.
        direction < 0 scrolls down; direction > 0 scrolls up (back-scroll).
        Returns True if a scroll event was emitted, False otherwise.
        """
        if not self.is_enabled or direction == 0:
            return False

        now = time.monotonic()
        if now - self.last_scroll_time < self.scroll_interval:
            return False

        delta = self.up_amount if direction > 0 else self.scroll_amount
        try:
            pyautogui.scroll(delta)
            self.last_scroll_time = now
            return True
        except pyautogui.FailSafeException:
            # User moved cursor to screen corner as an emergency stop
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
        drop_grace_period=0.6,
    ):
        self.mode = mode
        self.toggle_cooldown = toggle_cooldown
        self.drop_grace_period = drop_grace_period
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

        # 1. Explicit Back-Scroll (1 Finger): scrolls up while held and clears down latch
        if confirmed_gesture == Gesture.ONE_FINGER:
            self.latched_down = False
            return ScrollAction.UP

        # 2. Explicit Stop (Open Palm always stops; Closed Fist stops after drop grace period)
        if confirmed_gesture == Gesture.OPEN_PALM:
            self.latched_down = False
            return ScrollAction.IDLE

        if confirmed_gesture == Gesture.CLOSED_FIST:
            if (now - self._last_toggle_time) >= self.drop_grace_period:
                self.latched_down = False
            return ScrollAction.DOWN if self.latched_down else ScrollAction.IDLE

        # 3. Toggle Down-Scroll (2 Fingers edge-triggered with cooldown)
        if confirmed_gesture == Gesture.TWO_FINGERS:
            if self._peace_released and (now - self._last_toggle_time) >= self.toggle_cooldown:
                self.latched_down = not self.latched_down
                self._last_toggle_time = now
                self._peace_released = False

        return ScrollAction.DOWN if self.latched_down else ScrollAction.IDLE
