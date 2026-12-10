import unittest
from unittest.mock import patch

from engine.gesture_detector import Gesture
from engine.scroller import ScreenScroller, ScrollAction, ScrollController, ScrollMode


class TestScreenScroller(unittest.TestCase):
    def setUp(self):
        self.scroller = ScreenScroller()

    def test_default_configuration(self):
        self.assertIn("Ultra Slow", self.scroller.current_preset)
        # Small micro-steps at tight interval give smooth, non-choppy scrolling
        self.assertLess(self.scroller.scroll_amount, 0)
        self.assertGreater(self.scroller.up_amount, 0)
        self.assertGreater(self.scroller.scroll_interval, 0.04)
        self.assertLessEqual(self.scroller.scroll_interval, 0.10)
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

    @patch.object(ScreenScroller, "_is_cursor_in_failsafe_corner", return_value=False)
    @patch.object(ScreenScroller, "_emit_wheel")
    def test_bidirectional_scroll_and_error_safety(self, mock_emit, _mock_corner):
        self.scroller.last_scroll_time = -10.0
        self.assertTrue(self.scroller.trigger_scroll(direction=-1))
        mock_emit.assert_called_with(self.scroller.scroll_amount)

        self.scroller.last_scroll_time = -10.0
        self.assertTrue(self.scroller.trigger_scroll(direction=1))
        mock_emit.assert_called_with(self.scroller.up_amount)

        mock_emit.side_effect = OSError("Simulated OS error")
        self.scroller.last_scroll_time = -10.0
        self.assertFalse(self.scroller.trigger_scroll(direction=-1))

    @patch.object(ScreenScroller, "_is_cursor_in_failsafe_corner", return_value=True)
    @patch.object(ScreenScroller, "_emit_wheel")
    def test_corner_failsafe_disables_scroller(self, mock_emit, _mock_corner):
        self.scroller.last_scroll_time = -10.0
        self.assertFalse(self.scroller.trigger_scroll(direction=-1))
        self.assertTrue(self.scroller.failsafe_triggered)
        self.assertFalse(self.scroller.is_enabled)
        mock_emit.assert_not_called()


class TestScrollController(unittest.TestCase):
    def test_toggle_mode_hands_free_flow(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0)

        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=1.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=1.2), ScrollAction.DOWN)
        # Closed fist must NOT stop latched scrolling (even long after latching)
        self.assertEqual(ctrl.update(Gesture.CLOSED_FIST, Gesture.CLOSED_FIST, now=1.3), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.CLOSED_FIST, Gesture.CLOSED_FIST, now=5.0), ScrollAction.DOWN)
        # Only Open Palm stops it
        self.assertEqual(ctrl.update(Gesture.OPEN_PALM, Gesture.OPEN_PALM, now=5.2), ScrollAction.IDLE)

    def test_toggle_mode_open_palm_and_back_scroll(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0)

        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=2.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.OPEN_PALM, Gesture.OPEN_PALM, now=2.1), ScrollAction.IDLE)

        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=2.5), ScrollAction.IDLE)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=3.5), ScrollAction.DOWN)

        self.assertEqual(ctrl.update(Gesture.ONE_FINGER, Gesture.ONE_FINGER, now=3.6), ScrollAction.UP)
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=3.8), ScrollAction.IDLE)

    def test_toggle_mode_hold_peace_does_not_flicker(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=1.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=2.5), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=2.6), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=2.7), ScrollAction.IDLE)

    def test_hold_mode_instant_stop(self):
        ctrl = ScrollController(mode=ScrollMode.HOLD)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, now=1.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.ONE_FINGER, now=1.1), ScrollAction.UP)
        self.assertEqual(ctrl.update(Gesture.CLOSED_FIST, now=1.2), ScrollAction.IDLE)
        self.assertEqual(ctrl.update(Gesture.OPEN_PALM, now=1.3), ScrollAction.IDLE)
        self.assertEqual(ctrl.update(Gesture.NONE, now=1.4), ScrollAction.IDLE)

    def test_max_latch_timeout_stops_unattended_scroll(self):
        ctrl = ScrollController(mode=ScrollMode.TOGGLE, toggle_cooldown=1.0, max_latch_seconds=60.0)
        self.assertEqual(ctrl.update(Gesture.TWO_FINGERS, Gesture.TWO_FINGERS, now=10.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=40.0), ScrollAction.DOWN)
        self.assertEqual(ctrl.update(Gesture.NONE, Gesture.NONE, now=70.0), ScrollAction.IDLE)


if __name__ == "__main__":
    unittest.main()
