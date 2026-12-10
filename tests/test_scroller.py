import unittest
from unittest.mock import patch
import pyautogui

from engine.gesture_detector import Gesture
from engine.scroller import ScreenScroller, ScrollAction, ScrollController, ScrollMode


class TestScreenScroller(unittest.TestCase):
    def setUp(self):
        self.scroller = ScreenScroller()

    def test_default_configuration(self):
        self.assertIn("Ultra Slow", self.scroller.current_preset)
        self.assertLess(self.scroller.scroll_amount, 0)
        self.assertGreater(self.scroller.up_amount, 0)
        self.assertGreater(self.scroller.scroll_interval, 0.05)
        self.assertTrue(self.scroller.is_enabled)

    def test_speed_switching(self):
        for preset_name, cfg in ScreenScroller.SPEED_CONFIGS.items():
            self.scroller.set_speed(preset_name)
            self.assertEqual(self.scroller.current_preset, preset_name)
            self.assertEqual(self.scroller.scroll_amount, cfg["amount"])
            self.assertEqual(self.scroller.up_amount, cfg["up_amount"])

    def test_toggle_state(self):
        state1 = self.scroller.toggle()
        self.assertFalse(state1)
        self.assertFalse(self.scroller.is_enabled)

        state2 = self.scroller.toggle()
        self.assertTrue(state2)
        self.assertTrue(self.scroller.is_enabled)

    @patch("engine.scroller.pyautogui.scroll")
    def test_bidirectional_scroll_and_failsafe(self, mock_scroll):
        self.scroller.last_scroll_time = -10.0
        self.assertTrue(self.scroller.trigger_scroll(direction=-1))
        mock_scroll.assert_called_with(self.scroller.scroll_amount)

        self.scroller.last_scroll_time = -10.0
        self.assertTrue(self.scroller.trigger_scroll(direction=1))
        mock_scroll.assert_called_with(self.scroller.up_amount)

        # Simulate emergency mouse-corner FailSafeException
        mock_scroll.side_effect = pyautogui.FailSafeException("Corner failsafe")
        self.scroller.last_scroll_time = -10.0
        self.assertFalse(self.scroller.trigger_scroll(direction=-1))
        self.assertTrue(self.scroller.failsafe_triggered)
        self.assertFalse(self.scroller.is_enabled)


class TestScrollController(unittest.TestCase):
    def test_toggle_mode_hands_free_flow(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0)

        # Flash 2 fingers -> latches DOWN
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=1.0), ScrollAction.DOWN)
        # Hand dropped out of view -> stays DOWN!
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=1.2), ScrollAction.DOWN)
        # Closed fist does NOT stop latched scrolling (even long after latching)
        self.assertEqual(ctrl.update(Gesture.CLOSED_FIST, Gesture.CLOSED_FIST, now=1.3), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.CLOSED_FIST, Gesture.CLOSED_FIST, now=5.0), ScrollAction.DOWN)
        # Only Open Palm stops it!
        self.assertEqual(ctrl.update(Gesture.OPEN_PALM, Gesture.OPEN_PALM, now=5.2), ScrollAction.IDLE)

    def test_toggle_mode_open_palm_and_back_scroll(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0)

        # Latch DOWN
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=2.0), ScrollAction.DOWN)
        # Open palm stops immediately even within grace period
        self.assertEqual(ctrl.update(Gesture.OPEN_PALM, Gesture.OPEN_PALM, now=2.1), ScrollAction.IDLE)

        # Latch DOWN again after cooldown
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=2.5), ScrollAction.IDLE)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=3.5), ScrollAction.DOWN)

        # 1 finger back-scrolls UP while held and clears latch when released
        self.assertEqual(ctrl.update(Gesture.ONE_FINGER, Gesture.ONE_FINGER, now=3.6), ScrollAction.UP)
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=3.8), ScrollAction.IDLE)

    def test_toggle_mode_hold_peace_does_not_flicker(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=1.0), ScrollAction.DOWN)
        # Holding peace past cooldown without releasing does not toggle off
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=2.5), ScrollAction.DOWN)
        # Release and re-flash toggles OFF
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=2.6), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=2.7), ScrollAction.IDLE)

    def test_hold_mode_instant_stop(self):
        ctrl = ScrollController(mode=ScrollMode.HOLD)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, now=1.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.ONE_FINGER, now=1.1), ScrollAction.UP)
        self.assertEqual(ctrl.update(Gesture.CLOSED_FIST, now=1.2), ScrollAction.IDLE)
        self.assertEqual(ctrl.update(Gesture.OPEN_PALM, now=1.3), ScrollAction.IDLE)
        self.assertEqual(ctrl.update(Gesture.NONE, now=1.4), ScrollAction.IDLE)


if __name__ == "__main__":
    unittest.main()
