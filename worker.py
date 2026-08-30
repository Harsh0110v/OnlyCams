from __future__ import annotations

import logging
import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np
import pyautogui
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

import database
from constants import (
    ActionType,
    Gesture,
    SWIPE_GESTURES,
    PINCH_DISTANCE_THRESHOLD,
    VOLUME_STEPS,
    VOLUME_KEY_DELAY_S,
    MOUSE_DEAD_ZONE,
    MOUSE_ACTIVE_MARGIN_MIN,
    MOUSE_ACTIVE_MARGIN_MAX,
)

logger = logging.getLogger(__name__)

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0 

try:
    import mediapipe as mp
    _MEDIAPIPE_AVAILABLE = True
except ImportError: 
    mp = None
    _MEDIAPIPE_AVAILABLE = False
    logger.error("mediapipe is not installed; hand detection will be disabled")

_FINGER_JOINTS = {
    "thumb": (4, 3, 2),
    "index": (8, 6, 5),
    "middle": (12, 10, 9),
    "ring": (16, 14, 13),
    "pinky": (20, 18, 17),
}
_WRIST = 0
_THUMB_TIP = 4
_INDEX_TIP = 8


@dataclass
class _SwipeSample:
    t: float
    x: float
    y: float


@dataclass
class _GestureState:

    current_raw: Gesture = Gesture.NONE
    hold_start_ts: float = 0.0
    triggered_since_hold: bool = False
    last_trigger_ts: dict = field(default_factory=dict)  
    released: bool = True 


class CameraWorker(QObject):

    frame_ready = pyqtSignal(np.ndarray)
    gesture_detected = pyqtSignal(str)
    action_triggered = pyqtSignal(str, str)
    status_message = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._running = False
        self._cap: Optional[cv2.VideoCapture] = None
        self._hands = None

        self._camera_index = 0
        self._capture_w = 640
        self._capture_h = 480
        self._process_every_n = 3
        self._hold_time_ms = 600
        self._gesture_cooldown_ms = 900
        self._swipe_threshold = 0.13
        self._swipe_cooldown_ms = 700
        self._swipe_window_ms = 500
        self._mouse_sensitivity = 1.8
        self._mouse_smoothing_alpha = 0.4
        self._mirror_preview = True

        self._mappings: dict = {}
        self._custom_apps: dict = {}

        self._frame_count = 0
        self._state = _GestureState()
        self._swipe_history: deque[_SwipeSample] = deque(maxlen=32)
        self._swipe_cooldown_until = 0.0
        self._mouse_smoothed_x: Optional[float] = None
        self._mouse_smoothed_y: Optional[float] = None
        self._in_mouse_mode = False

        self._screen_w, self._screen_h = 1920, 1080
        try:
            self._screen_w, self._screen_h = pyautogui.size()
        except Exception:
            logger.exception("Could not read screen size, using default 1920x1080")

        self.reload_settings()

    @pyqtSlot()
    def reload_settings(self):
        """Reload mappings / settings / custom apps from the database.
        Safe to call while the worker is running (e.g. after the user
        edits Settings or Gesture Mapping tabs)."""
        try:
            settings = database.get_all_settings()
            self._camera_index = int(settings.get("camera_index", 0))
            self._capture_w = int(settings.get("capture_width", 640))
            self._capture_h = int(settings.get("capture_height", 480))
            self._process_every_n = max(1, int(settings.get("process_every_n_frames", 3)))
            self._hold_time_ms = int(settings.get("hold_time_ms", 600))
            self._gesture_cooldown_ms = int(settings.get("gesture_cooldown_ms", 900))
            self._swipe_threshold = float(settings.get("swipe_threshold", 0.13))
            self._swipe_cooldown_ms = int(settings.get("swipe_cooldown_ms", 700))
            self._mouse_sensitivity = float(settings.get("mouse_sensitivity", 1.8))
            self._mouse_smoothing_alpha = float(settings.get("mouse_smoothing_alpha", 0.4))
            self._mirror_preview = str(settings.get("mirror_preview", "1")) == "1"

            self._mappings = database.get_all_mappings()
            self._custom_apps = database.get_custom_apps()
            logger.info("Settings reloaded")
        except Exception:
            logger.exception("Failed to reload settings; keeping previous values")
            self.error_occurred.emit("Failed to reload settings, using previous values.")

    @pyqtSlot()
    def stop(self):
        self._running = False

    @pyqtSlot()
    def run(self):
        """Main capture/process loop. Intended to run in a QThread via
        `thread.started.connect(worker.run)`."""
        self._running = True
        try:
            self._open_camera()
        except Exception as exc:
            logger.exception("Failed to open camera")
            self.error_occurred.emit(f"Could not open camera: {exc}")
            self._running = False

        if _MEDIAPIPE_AVAILABLE and self._hands is None:
            try:
                self._hands = mp.solutions.hands.Hands(
                    static_image_mode=False,
                    max_num_hands=1,
                    min_detection_confidence=0.6,
                    min_tracking_confidence=0.5,
                )
            except Exception:
                logger.exception("Failed to initialize MediaPipe Hands")
                self.error_occurred.emit("Failed to initialize hand detection (MediaPipe).")
                self._hands = None

        self.status_message.emit("Camera worker started")

        while self._running:
            try:
                self._loop_once()
            except Exception:
                logger.exception("Unhandled error in capture loop; continuing")
                self.error_occurred.emit("Unexpected error in gesture loop (see log). Continuing.")
                time.sleep(0.05)

        self._cleanup()
        self.finished.emit()

    def _open_camera(self):
        self._cap = cv2.VideoCapture(self._camera_index)
        if not self._cap.isOpened():
            raise RuntimeError(f"Camera index {self._camera_index} could not be opened")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._capture_w)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._capture_h)
        try:
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            logger.debug("Backend does not support CAP_PROP_BUFFERSIZE", exc_info=True)

    def _cleanup(self):
        try:
            if self._cap is not None:
                self._cap.release()
        except Exception:
            logger.exception("Error releasing camera")
        try:
            if self._hands is not None:
                self._hands.close()
        except Exception:
            logger.exception("Error closing MediaPipe Hands")
        self.status_message.emit("Camera worker stopped")

    def _loop_once(self):
        if self._cap is None or not self._cap.isOpened():
            self.error_occurred.emit("Camera is not available.")
            self._running = False
            return

        ok, frame = self._cap.read()
        if not ok or frame is None:
            # Transient camera glitch -- don't crash, just skip this tick.
            time.sleep(0.02)
            return

        if self._mirror_preview:
            frame = cv2.flip(frame, 1)
        self.frame_ready.emit(frame)

        self._frame_count += 1
        if not self._in_mouse_mode and self._frame_count % self._process_every_n != 0:
            return

        if self._hands is None:
            return

        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb.flags.writeable = False
            results = self._hands.process(rgb)
        except Exception:
            logger.exception("MediaPipe processing failed for this frame")
            return

        now = time.monotonic()

        if not results.multi_hand_landmarks:
            self._on_no_hand(now)
            return

        landmarks = results.multi_hand_landmarks[0].landmark
        swipe = self._detect_swipe(landmarks, now)
        if swipe is not None:
            self._reset_static_hold(now, released=True)
            self.gesture_detected.emit(swipe.value)
            self._maybe_fire(swipe, now, is_swipe=True)
            return

        gesture = self._classify_gesture(landmarks)
        self.gesture_detected.emit(gesture.value)

        mapped_action = self._mappings.get(gesture.value, {}).get("action")
        if mapped_action == ActionType.MOUSE_MODE.value:
            self._in_mouse_mode = True
            self._handle_mouse_mode(landmarks)
            # Being in mouse mode shouldn't leave a stale hold timer for
            # a different gesture running.
            self._reset_static_hold(now, released=True, raw=gesture)
            return
        else:
            if self._in_mouse_mode:
                self._in_mouse_mode = False
                self._mouse_smoothed_x = None  # left mouse mode, reset smoothing baseline
                self._mouse_smoothed_y = None

        self._handle_gesture(gesture, now)

    def _on_no_hand(self, now: float):
        self.gesture_detected.emit(Gesture.NONE.value)
        self._swipe_history.clear()
        self._in_mouse_mode = False
        self._mouse_smoothed_x = None
        self._mouse_smoothed_y = None
        self._reset_static_hold(now, released=True, raw=Gesture.NONE)

    @staticmethod
    def _dist(a, b) -> float:
        return math.hypot(a.x - b.x, a.y - b.y)

    def _fingers_extended(self, landmarks) -> list[bool]:
        """Distance-based extension test: a finger is "extended" when its
        tip is meaningfully farther from the wrist than its pip/ip joint.
        This is robust to hand rotation/orientation, unlike a plain
        y-coordinate comparison."""
        wrist = landmarks[_WRIST]
        extended = []
        for name in ("thumb", "index", "middle", "ring", "pinky"):
            tip_i, pip_i, _mcp_i = _FINGER_JOINTS[name]
            tip = landmarks[tip_i]
            pip = landmarks[pip_i]
            dist_tip = self._dist(tip, wrist)
            dist_pip = self._dist(pip, wrist)
            margin = 1.05 if name == "thumb" else 1.1
            extended.append(dist_tip > dist_pip * margin)
        return extended

    def _classify_gesture(self, landmarks) -> Gesture:
        try:
            extended = self._fingers_extended(landmarks) 

            thumb_tip = landmarks[_THUMB_TIP]
            index_tip = landmarks[_INDEX_TIP]
            pinch_dist = self._dist(thumb_tip, index_tip)
            if pinch_dist < PINCH_DISTANCE_THRESHOLD:
                return Gesture.PINCH

            if all(extended):
                return Gesture.OPEN_PALM

            if not any(extended):
                return Gesture.FIST
            if extended[1] and not extended[0] and not any(extended[2:]):
                return Gesture.POINTING

            if extended[1] and extended[2] and not extended[0] and not any(extended[3:]):
                return Gesture.PEACE

            if (extended[1] and extended[2] and extended[3]
                    and not extended[0] and not extended[4]):
                return Gesture.THREE_FINGERS

            if extended[0] and not any(extended[1:]):
                wrist = landmarks[_WRIST]
                # Image y grows downward: a smaller y means "higher" on screen.
                if thumb_tip.y < wrist.y - 0.05:
                    return Gesture.THUMBS_UP
                if thumb_tip.y > wrist.y + 0.05:
                    return Gesture.THUMBS_DOWN

            return Gesture.NONE
        except (IndexError, AttributeError, TypeError):
            logger.exception("Gesture classification failed for this frame")
            return Gesture.NONE

    def _hand_center(self, landmarks) -> tuple[float, float]:
        wrist = landmarks[_WRIST]
        middle_mcp = landmarks[_FINGER_JOINTS["middle"][2]]
        return ((wrist.x + middle_mcp.x) / 2.0, (wrist.y + middle_mcp.y) / 2.0)

    def _detect_swipe(self, landmarks, now: float) -> Optional[Gesture]:
        if now < self._swipe_cooldown_until:
            cx, cy = self._hand_center(landmarks)
            self._swipe_history.append(_SwipeSample(now, cx, cy))
            return None

        cx, cy = self._hand_center(landmarks)
        self._swipe_history.append(_SwipeSample(now, cx, cy))

        window_s = self._swipe_window_ms / 1000.0
        while self._swipe_history and (now - self._swipe_history[0].t) > window_s:
            self._swipe_history.popleft()

        if len(self._swipe_history) < 3:
            return None

        start = self._swipe_history[0]
        dx = cx - start.x
        dy = cy - start.y

        if abs(dx) < self._swipe_threshold and abs(dy) < self._swipe_threshold:
            return None

        if abs(dx) >= abs(dy):
            gesture = Gesture.SWIPE_RIGHT if dx > 0 else Gesture.SWIPE_LEFT
        else:
            gesture = Gesture.SWIPE_DOWN if dy > 0 else Gesture.SWIPE_UP

        self._swipe_history.clear()
        self._swipe_cooldown_until = now + (self._swipe_cooldown_ms / 1000.0)
        return gesture

    def _reset_static_hold(self, now: float, released: bool, raw: Gesture = Gesture.NONE):
        self._state.current_raw = raw
        self._state.hold_start_ts = now
        self._state.triggered_since_hold = False
        self._state.released = released or (raw == Gesture.NONE)

    def _handle_gesture(self, gesture: Gesture, now: float):
        state = self._state

        if gesture != state.current_raw:
            # New raw gesture -> reset the hold timer, per requirement 3.
            was_none = state.current_raw == Gesture.NONE
            state.current_raw = gesture
            state.hold_start_ts = now
            state.triggered_since_hold = False
            if gesture == Gesture.NONE:
                state.released = True
           
            return

        if gesture == Gesture.NONE:
            state.released = True
            return

        if state.triggered_since_hold:
            return  # already fired for this continuous hold; wait for release

        if not state.released:
            return  # gesture hasn't been released since its last trigger

        held_ms = (now - state.hold_start_ts) * 1000.0
        if held_ms < self._hold_time_ms:
            return

        self._maybe_fire(gesture, now, is_swipe=False)
        state.triggered_since_hold = True
        state.released = False

    def _maybe_fire(self, gesture: Gesture, now: float, is_swipe: bool):
        last_ts = self._state.last_trigger_ts.get(gesture.value, 0.0)
        cooldown_s = (self._swipe_cooldown_ms if is_swipe else self._gesture_cooldown_ms) / 1000.0
        if (now - last_ts) < cooldown_s:
            return

        self._state.last_trigger_ts[gesture.value] = now
        mapping = self._mappings.get(gesture.value)
        if not mapping:
            return
        action = mapping.get("action", ActionType.NONE.value)
        if action in (ActionType.NONE.value, ActionType.MOUSE_MODE.value):
            return

        self._execute_action(gesture, action, mapping.get("custom_app_path"))
    def _handle_mouse_mode(self, landmarks):
        try:
            index_tip = landmarks[_INDEX_TIP]
            raw_x, raw_y = index_tip.x, index_tip.y

            margin = min(
                MOUSE_ACTIVE_MARGIN_MAX,
                max(MOUSE_ACTIVE_MARGIN_MIN, 0.4 / max(self._mouse_sensitivity, 0.01)),
            )
            span = 1.0 - 2 * margin
            target_x = min(1.0, max(0.0, (raw_x - margin) / span))
            target_y = min(1.0, max(0.0, (raw_y - margin) / span))

            if self._mouse_smoothed_x is None:
                # Snap straight to the target on the first frame of a new
                # mouse-mode session instead of easing in from a stale
                # position -- avoids a visible slide-in.
                self._mouse_smoothed_x = target_x
                self._mouse_smoothed_y = target_y
            else:
                alpha = self._mouse_smoothing_alpha
                prev_x, prev_y = self._mouse_smoothed_x, self._mouse_smoothed_y
                self._mouse_smoothed_x = alpha * target_x + (1 - alpha) * prev_x
                self._mouse_smoothed_y = alpha * target_y + (1 - alpha) * prev_y

                if (abs(self._mouse_smoothed_x - prev_x) < MOUSE_DEAD_ZONE
                        and abs(self._mouse_smoothed_y - prev_y) < MOUSE_DEAD_ZONE):
                    return  # movement too small to bother nudging the OS cursor

            screen_x = self._mouse_smoothed_x * self._screen_w
            screen_y = self._mouse_smoothed_y * self._screen_h
            pyautogui.moveTo(screen_x, screen_y, duration=0)
        except Exception:
            logger.exception("Mouse mode update failed")

    def _execute_action(self, gesture: Gesture, action: str, custom_app_path: Optional[str]):
        try:
            if action == ActionType.VOLUME_UP.value:
                self._press_volume_keys("volumeup")
            elif action == ActionType.VOLUME_DOWN.value:
                self._press_volume_keys("volumedown")
            elif action == ActionType.MUTE.value:
                pyautogui.press("volumemute")
            elif action == ActionType.PLAY_PAUSE.value:
                pyautogui.press("playpause")
            elif action == ActionType.NEXT_TRACK.value:
                pyautogui.press("nexttrack")
            elif action == ActionType.PREV_TRACK.value:
                pyautogui.press("prevtrack")
            elif action == ActionType.LEFT_CLICK.value:
                pyautogui.click(button="left")
            elif action == ActionType.RIGHT_CLICK.value:
                pyautogui.click(button="right")
            elif action == ActionType.DOUBLE_CLICK.value:
                pyautogui.doubleClick()
            elif action == ActionType.SCREENSHOT.value:
                self._take_screenshot()
            elif action == ActionType.OPEN_BROWSER.value:
                import webbrowser
                webbrowser.open("https://www.google.com")
            elif action == ActionType.CUSTOM_APP.value:
                self._launch_custom_app(custom_app_path)
            else:
                logger.warning("Unknown action '%s' for gesture '%s'", action, gesture.value)
                return

            self.action_triggered.emit(gesture.value, action)
            try:
                database.add_history(gesture.value, action)
            except Exception:
                logger.exception("Failed to log history entry")

        except Exception:
            logger.exception("Failed to execute action '%s' for gesture '%s'", action, gesture.value)
            self.error_occurred.emit(f"Failed to execute action: {action}")

    def _press_volume_keys(self, key: str):
        for _ in range(VOLUME_STEPS):
            try:
                pyautogui.press(key)
            except Exception:
                logger.exception("pyautogui.press('%s') failed", key)
                break
            time.sleep(VOLUME_KEY_DELAY_S)

    def _take_screenshot(self):
        import os
        from datetime import datetime as _dt

        try:
            screenshots_dir = os.path.join(os.path.expanduser("~"), "GestureControlScreenshots")
            os.makedirs(screenshots_dir, exist_ok=True)
            filename = f"screenshot_{_dt.now().strftime('%Y%m%d_%H%M%S')}.png"
            path = os.path.join(screenshots_dir, filename)
            img = pyautogui.screenshot()
            img.save(path)
            self.status_message.emit(f"Screenshot saved to {path}")
        except Exception:
            logger.exception("Screenshot failed")
            self.error_occurred.emit("Failed to take screenshot.")

    def _launch_custom_app(self, path: Optional[str]):
        if not path:
            logger.warning("Custom app action fired with no configured path")
            self.error_occurred.emit("No custom application path configured for this gesture.")
            return
        try:
            import subprocess
            subprocess.Popen([path], shell=False)
        except Exception:
            logger.exception("Failed to launch custom app: %s", path)
            self.error_occurred.emit(f"Failed to launch application: {path}")
