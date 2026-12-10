import unittest
import numpy as np

from engine.gesture_detector import Gesture, GestureDetector


class MockLandmark:
    def __init__(self, x, y, z=0.0):
        self.x = x
        self.y = y
        self.z = z


class TestGestureDetector(unittest.TestCase):
    def setUp(self):
        self.detector = GestureDetector()

    def tearDown(self):
        self.detector.close()

    def _build_fist_landmarks(self):
        points = [MockLandmark(0.5, 0.8) for _ in range(21)]
        for idx in [1, 2, 5, 9, 13, 17]:
            points[idx] = MockLandmark(0.5, 0.6)
        for idx in [3, 6, 10, 14, 18]:
            points[idx] = MockLandmark(0.5, 0.55)
        for idx in [7, 11, 15, 19]:
            points[idx] = MockLandmark(0.5, 0.60)
        for idx in [4, 8, 12, 16, 20]:
            points[idx] = MockLandmark(0.5, 0.65)
        return points

    def _straighten_finger(self, hand, tip, dip, pip, mcp, x):
        hand[mcp] = MockLandmark(x, 0.60)
        hand[pip] = MockLandmark(x, 0.45)
        hand[dip] = MockLandmark(x, 0.35)
        hand[tip] = MockLandmark(x, 0.20)

    def test_closed_palm_does_not_trigger(self):
        closed_hand = self._build_fist_landmarks()
        gesture, _ = self.detector.classify_hand(closed_hand)
        is_peace, _ = self.detector.evaluate_hand(closed_hand)
        self.assertEqual(gesture, Gesture.OTHER)
        self.assertFalse(is_peace, "Closed hand must not trigger scroll")

    def test_exact_two_fingers_triggers(self):
        hand = self._build_fist_landmarks()
        self._straighten_finger(hand, 8, 7, 6, 5, 0.45)
        self._straighten_finger(hand, 12, 11, 10, 9, 0.55)
        hand[12] = MockLandmark(0.55, 0.18)

        gesture, _ = self.detector.classify_hand(hand)
        is_peace, _ = self.detector.evaluate_hand(hand)
        self.assertEqual(gesture, Gesture.TWO_FINGERS)
        self.assertTrue(is_peace, "Strict 2-finger sign must trigger scroll")

    def test_far_distance_small_hand_triggers(self):
        """Scale-invariant check: sitting far from webcam (~3x smaller hand) still detects 2 fingers."""
        hand = self._build_fist_landmarks()
        self._straighten_finger(hand, 8, 7, 6, 5, 0.45)
        self._straighten_finger(hand, 12, 11, 10, 9, 0.55)
        # Scale all points down to 30% size around (0.5, 0.5)
        small_hand = [
            MockLandmark(0.5 + (p.x - 0.5) * 0.30, 0.5 + (p.y - 0.5) * 0.30, p.z)
            for p in hand
        ]
        gesture, _ = self.detector.classify_hand(small_hand)
        self.assertEqual(gesture, Gesture.TWO_FINGERS)

    def test_one_finger_classified_for_back_scroll(self):
        hand = self._build_fist_landmarks()
        self._straighten_finger(hand, 8, 7, 6, 5, 0.45)

        gesture, _ = self.detector.classify_hand(hand)
        is_peace, _ = self.detector.evaluate_hand(hand)
        self.assertEqual(gesture, Gesture.ONE_FINGER)
        self.assertFalse(is_peace, "1 finger must not trigger 2-finger down scroll")

    def test_open_palm_classified_as_stop(self):
        hand = self._build_fist_landmarks()
        for idx, (tip, dip, pip, mcp) in enumerate(
            [(8, 7, 6, 5), (12, 11, 10, 9), (16, 15, 14, 13), (20, 19, 18, 17)]
        ):
            self._straighten_finger(hand, tip, dip, pip, mcp, 0.40 + idx * 0.07)

        gesture, _ = self.detector.classify_hand(hand)
        is_peace, _ = self.detector.evaluate_hand(hand)
        self.assertEqual(gesture, Gesture.OPEN_PALM)
        self.assertFalse(is_peace, "Open palm must not trigger scroll")

    def test_flip_invariance(self):
        hand = self._build_fist_landmarks()
        self._straighten_finger(hand, 8, 7, 6, 5, 0.42)
        self._straighten_finger(hand, 12, 11, 10, 9, 0.52)

        mirrored = [MockLandmark(1.0 - pt.x, pt.y, pt.z) for pt in hand]
        g1, _ = self.detector.classify_hand(hand)
        g2, _ = self.detector.classify_hand(mirrored)
        self.assertEqual(g1, Gesture.TWO_FINGERS)
        self.assertEqual(g1, g2)

    def test_malformed_inputs_safe(self):
        self.assertEqual(self.detector.classify_hand(None)[0], Gesture.NONE)
        self.assertEqual(self.detector.classify_hand([])[0], Gesture.NONE)
        self.assertEqual(
            self.detector.detect_gesture(None),
            (Gesture.NONE, Gesture.NONE, None),
        )
        self.assertEqual(
            self.detector.detect_gesture(np.array([], dtype=np.uint8)),
            (Gesture.NONE, Gesture.NONE, None),
        )


if __name__ == "__main__":
    unittest.main()
