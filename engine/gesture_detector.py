"""
High-Precision, Low-Latency Gesture Detector using Google MediaPipe Hands.

Detects four distinct, unambiguous hand states:
- TWO_FINGERS: Index & Middle extended up; Ring, Pinky, Thumb folded (Scroll Down / Toggle)
- ONE_FINGER:  Index extended up; Middle, Ring, Pinky, Thumb folded (Scroll Back Up)
- OPEN_PALM:   All 4 main fingers extended (Deliberate Stop)
- CLOSED_FIST: All 4 main fingers curled into palm (Stop / Idle)
"""

import os
import math

# Suppress C++ TensorFlow and MediaPipe stderr logs
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['GLOG_minloglevel'] = '3'

import cv2
import mediapipe as mp


class Gesture:
    NONE = "NONE"
    TWO_FINGERS = "TWO_FINGERS"
    ONE_FINGER = "ONE_FINGER"
    OPEN_PALM = "OPEN_PALM"
    CLOSED_FIST = "CLOSED_FIST"
    OTHER = "OTHER"


class GestureDetector:
    # Minimum consecutive frames needed to confirm each gesture
    CONFIRM_FRAMES = {
        Gesture.TWO_FINGERS: 2,
        Gesture.ONE_FINGER: 2,
        Gesture.OPEN_PALM: 2,
        Gesture.CLOSED_FIST: 3,
    }

    def __init__(
        self,
        min_detection_confidence=0.65,
        min_tracking_confidence=0.55,
        model_complexity=0,
    ):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            model_complexity=model_complexity,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.mp_draw = mp.solutions.drawing_utils

        self._last_raw_gesture = Gesture.NONE
        self._streak = 0
        self.required_consecutive_frames = self.CONFIRM_FRAMES[Gesture.TWO_FINGERS]

    @staticmethod
    def _dist(p1, p2):
        """Euclidean distance in 2D normalized coordinates."""
        return math.hypot(p1.x - p2.x, p1.y - p2.y)

    def _is_finger_extended(self, landmarks, tip_i, dip_i, pip_i, mcp_i, wrist_i=0):
        """
        Verifies if a finger is clearly extended upward.
        Uses strict joint height order, knuckle-to-tip ratio, and wrist clearance.
        """
        tip = landmarks[tip_i]
        dip = landmarks[dip_i]
        pip = landmarks[pip_i]
        mcp = landmarks[mcp_i]
        wrist = landmarks[wrist_i]

        # 1. Height order: tip highest (smallest y), then dip, pip, mcp
        if not (tip.y < dip.y < pip.y and tip.y < mcp.y):
            return False

        # 2. Elongation check: knuckle-to-tip vs knuckle-to-pip
        d_tip_mcp = self._dist(tip, mcp)
        d_pip_mcp = self._dist(pip, mcp)
        if d_pip_mcp <= 0.0001:
            return False
        if (d_tip_mcp / d_pip_mcp) < 1.55:
            return False

        # 3. Distance from wrist
        if self._dist(tip, wrist) < self._dist(pip, wrist) * 1.15:
            return False

        return True

    def _is_finger_curled(self, landmarks, tip_i, dip_i, pip_i, mcp_i, wrist_i=0):
        """Verifies if a finger is folded or curled into the palm."""
        tip = landmarks[tip_i]
        dip = landmarks[dip_i]
        pip = landmarks[pip_i]
        mcp = landmarks[mcp_i]
        wrist = landmarks[wrist_i]

        if tip.y > pip.y or tip.y > dip.y:
            return True

        d_tip_mcp = self._dist(tip, mcp)
        d_pip_mcp = self._dist(pip, mcp)
        if d_pip_mcp > 0.0001 and (d_tip_mcp / d_pip_mcp) < 1.25:
            return True

        if self._dist(tip, wrist) <= self._dist(pip, wrist) * 1.05:
            return True

        return False

    def classify_hand(self, landmarks):
        """
        Classifies 21 hand landmarks into one of the Gesture constants.
        Returns (gesture_str, debug_info).
        """
        if not landmarks or len(landmarks) < 21:
            return Gesture.NONE, {"valid": False}

        index_up = self._is_finger_extended(landmarks, 8, 7, 6, 5)
        middle_up = self._is_finger_extended(landmarks, 12, 11, 10, 9)
        ring_up = self._is_finger_extended(landmarks, 16, 15, 14, 13)
        pinky_up = self._is_finger_extended(landmarks, 20, 19, 18, 17)

        index_folded = self._is_finger_curled(landmarks, 8, 7, 6, 5)
        middle_folded = self._is_finger_curled(landmarks, 12, 11, 10, 9)
        ring_folded = self._is_finger_curled(landmarks, 16, 15, 14, 13)
        pinky_folded = self._is_finger_curled(landmarks, 20, 19, 18, 17)

        thumb_tip = landmarks[4]
        thumb_mcp = landmarks[2]
        middle_mcp = landmarks[9]
        index_pip = landmarks[6]

        thumb_folded = (
            (self._dist(thumb_tip, middle_mcp) < self._dist(thumb_mcp, middle_mcp) * 1.40)
            or (thumb_tip.y > index_pip.y)
        )

        # Clearance checks prevent borderline bent fingers from misclassifying
        two_fingers_clearance = (
            landmarks[8].y < landmarks[16].y - 0.06
            and landmarks[12].y < landmarks[16].y - 0.06
            and landmarks[8].y < landmarks[20].y - 0.06
            and landmarks[12].y < landmarks[20].y - 0.06
        )
        one_finger_clearance = (
            landmarks[8].y < landmarks[12].y - 0.06
            and landmarks[8].y < landmarks[16].y - 0.06
            and landmarks[8].y < landmarks[20].y - 0.06
        )

        if (
            index_up
            and middle_up
            and ring_folded
            and pinky_folded
            and thumb_folded
            and two_fingers_clearance
        ):
            gesture = Gesture.TWO_FINGERS
        elif (
            index_up
            and middle_folded
            and ring_folded
            and pinky_folded
            and thumb_folded
            and one_finger_clearance
        ):
            gesture = Gesture.ONE_FINGER
        elif index_up and middle_up and ring_up and pinky_up:
            gesture = Gesture.OPEN_PALM
        elif index_folded and middle_folded and ring_folded and pinky_folded:
            gesture = Gesture.CLOSED_FIST
        else:
            gesture = Gesture.OTHER

        debug_info = {
            "gesture": gesture,
            "index_up": index_up,
            "middle_up": middle_up,
            "ring_up": ring_up,
            "pinky_up": pinky_up,
            "ring_folded": ring_folded,
            "pinky_folded": pinky_folded,
            "thumb_folded": thumb_folded,
            "is_valid": gesture == Gesture.TWO_FINGERS,
        }
        return gesture, debug_info

    def evaluate_hand(self, landmarks):
        """
        Backward-compatible helper returning (is_two_fingers, debug_info).
        """
        gesture, info = self.classify_hand(landmarks)
        return gesture == Gesture.TWO_FINGERS, info

    def detect_gesture(self, frame, draw_preview=False):
        """
        Processes a BGR frame with minimal memory overhead.
        Returns:
            confirmed_gesture (str): Confirmed Gesture after streak debouncing, or Gesture.NONE.
            raw_gesture (str): Unfiltered single-frame gesture classification.
            annotated_frame (ndarray or None): Preview frame if draw_preview=True.
        """
        if frame is None or not hasattr(frame, "shape") or len(frame.shape) != 3 or frame.size == 0:
            self._last_raw_gesture = Gesture.NONE
            self._streak = 0
            return Gesture.NONE, Gesture.NONE, None

        # Only mirror-flip when rendering a visual preview; geometric checks are flip-invariant
        working_frame = cv2.flip(frame, 1) if draw_preview else frame
        rgb_frame = cv2.cvtColor(working_frame, cv2.COLOR_BGR2RGB)
        rgb_frame.flags.writeable = False
        results = self.hands.process(rgb_frame)

        raw_gesture = Gesture.NONE
        annotated_frame = working_frame if draw_preview else None

        if results.multi_hand_landmarks:
            hand_landmarks = results.multi_hand_landmarks[0]
            if draw_preview and annotated_frame is not None:
                self.mp_draw.draw_landmarks(
                    annotated_frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS
                )
            raw_gesture, _ = self.classify_hand(hand_landmarks.landmark)

        # Streak debouncing (instant reset on NONE or gesture change)
        if raw_gesture in self.CONFIRM_FRAMES:
            if raw_gesture == self._last_raw_gesture:
                self._streak += 1
            else:
                self._last_raw_gesture = raw_gesture
                self._streak = 1

            needed = self.CONFIRM_FRAMES[raw_gesture]
            confirmed_gesture = raw_gesture if self._streak >= needed else Gesture.NONE
        else:
            self._last_raw_gesture = Gesture.NONE
            self._streak = 0
            confirmed_gesture = Gesture.NONE

        return confirmed_gesture, raw_gesture, annotated_frame

    def process_frame(self, frame, draw_preview=False):
        """
        Legacy helper: returns (should_scroll_down, annotated_frame).
        """
        confirmed, _, annotated_frame = self.detect_gesture(frame, draw_preview=draw_preview)
        return confirmed == Gesture.TWO_FINGERS, annotated_frame

    def close(self):
        self.hands.close()
