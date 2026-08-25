import cv2
import mediapipe as mp
import numpy as np
import pyautogui
import webbrowser
import subprocess
import os
from datetime import datetime
from PyQt6.QtCore import QObject, pyqtSignal, QThread, QMutex, QWaitCondition
from constants import Gesture
import database as db
import logging

logger = logging.getLogger(__name__)

class CameraWorker(QObject):

    frame_ready = pyqtSignal(np.ndarray)       
    gesture_updated = pyqtSignal(str, float)   
    action_executed = pyqtSignal(str, str)     
    status_message = pyqtSignal(str)
    fps_updated = pyqtSignal(float)

    def __init__(self, camera_index=0):
        super().__init__()
        self.camera_index = camera_index
        self.running = False
        self.mutex = QMutex()
        self.cond = QWaitCondition()
        self.cap = None
        self.hands = None
        self.mp_drawing = mp.solutions.drawing_utils
        self.mp_hands = mp.solutions.hands

        self.prev_gesture = None
        self.gesture_start_time = None
        self.cooldown_until = None
        self.last_action_time = 0

        self.hand_centers = []
        self.swipe_buffer = 10

        self.smooth_x = None
        self.smooth_y = None
        self.smoothing_factor = 0.7

        self.frame_count = 0
        self.fps_timer = 0
        self.current_fps = 0

    def start(self):
        self.running = True
        self.thread = QThread()
        self.moveToThread(self.thread)
        self.thread.started.connect(self._run)
        self.thread.start()
        logger.info("Camera worker started.")

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.quit()
            self.thread.wait()
            self.thread = None
        if self.cap:
            self.cap.release()
        logger.info("Camera worker stopped.")

    def _run(self):
        confidence_thresh = float(db.get_setting("confidence_threshold") or 0.7)
        sensitivity = float(db.get_setting("cursor_sensitivity") or 1.0)
        volume_step = int(db.get_setting("volume_step") or 5)

        self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            self.status_message.emit(f"Failed to open camera {self.camera_index}")
            logger.error(f"Camera {self.camera_index} not available.")
            return
        self.status_message.emit(f"Camera {self.camera_index} opened.")

        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            min_detection_confidence=confidence_thresh,
            min_tracking_confidence=0.5
        )

        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from comtypes import CLSCTX_ALL
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            self.volume_interface = interface.QueryInterface(IAudioEndpointVolume)
        except Exception as e:
            logger.warning("pycaw not available, volume control will use keyboard shortcuts.")
            self.volume_interface = None

        last_frame_time = cv2.getTickCount()
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                continue 

            annotated, gesture_name, confidence, landmarks = self._process_frame(frame)

            self.frame_ready.emit(annotated)

            self.frame_count += 1
            now = cv2.getTickCount()
            elapsed = (now - last_frame_time) / cv2.getTickFrequency()
            if elapsed >= 1.0:
                self.current_fps = self.frame_count / elapsed
                self.fps_updated.emit(self.current_fps)
                self.frame_count = 0
                last_frame_time = now

            if gesture_name != Gesture.NONE.value and confidence >= confidence_thresh:
                self.gesture_updated.emit(gesture_name, confidence)
                self._handle_gesture(gesture_name, landmarks, sensitivity, volume_step)
            else:
                self.gesture_updated.emit(Gesture.NONE.value, 0.0)

            QThread.msleep(10)

        self.cap.release()
        self.status_message.emit("Camera stopped.")

    def _process_frame(self, frame):
        """Return (annotated_frame, gesture_name, confidence, landmarks)."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(rgb)
        annotated = frame.copy()
        gesture = Gesture.NONE.value
        confidence = 0.0
        landmarks = []

        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                self.mp_drawing.draw_landmarks(
                    annotated,
                    hand_landmarks,
                    self.mp_hands.HAND_CONNECTIONS,
                    self.mp_drawing.DrawingSpec(color=(0,255,0), thickness=2, circle_radius=2),
                    self.mp_drawing.DrawingSpec(color=(0,0,255), thickness=2)
                )
                h, w, _ = frame.shape
                lm_list = [(lm.x, lm.y, lm.z) for lm in hand_landmarks.landmark]
                landmarks = lm_list
                gesture, confidence = self._classify_gesture(lm_list, w, h)
                break  

        return annotated, gesture, confidence, landmarks

    def _classify_gesture(self, landmarks, w, h):
        """Classify static gestures and detect swipes."""
        if not landmarks:
            return Gesture.NONE.value, 0.0

        tips = [4, 8, 12, 16, 20]
        tip_pos = [(landmarks[i][0], landmarks[i][1]) for i in tips]

        pip_pos = [(landmarks[i][0], landmarks[i][1]) for i in [2,6,10,14,18]]
        extended = []
        for i in range(5):
            extended.append(tip_pos[i][1] < pip_pos[i][1])

        thumb_tip = landmarks[4]
        index_mcp = landmarks[5]
        thumb_extended = abs(thumb_tip[0] - index_mcp[0]) > 0.05 

        confidence = 0.9
        gesture = Gesture.NONE.value

        if all(extended) and thumb_extended:
            gesture = Gesture.OPEN_PALM.value
        elif not any(extended) and not thumb_extended:
            gesture = Gesture.FIST.value
        elif extended[0] and not any(extended[1:]) and thumb_extended:
            gesture = Gesture.THUMBS_UP.value
        elif extended[0] and extended[1] and not any(extended[2:]) and thumb_extended:
            gesture = Gesture.VICTORY.value
        elif extended[1] and not any(extended[0]) and not any(extended[2:]):
            gesture = Gesture.POINT.value
        elif thumb_extended and extended[1] and not any(extended[2:]) and not extended[0]:
            thumb_tip = landmarks[4]
            index_tip = landmarks[8]
            dist = ((thumb_tip[0]-index_tip[0])**2 + (thumb_tip[1]-index_tip[1])**2)**0.5
            if dist < 0.03:
                gesture = Gesture.OK.value

        wrist = landmarks[0]
        middle_mcp = landmarks[9]
        center = ((wrist[0]+middle_mcp[0])/2, (wrist[1]+middle_mcp[1])/2)

        self.hand_centers.append(center)
        if len(self.hand_centers) > self.swipe_buffer:
            self.hand_centers.pop(0)

        if len(self.hand_centers) >= self.swipe_buffer:
            start = self.hand_centers[0]
            end = self.hand_centers[-1]
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            if abs(dx) > 0.05 or abs(dy) > 0.05:
                if abs(dx) > abs(dy):
                    gesture = Gesture.SWIPE_RIGHT.value if dx > 0 else Gesture.SWIPE_LEFT.value
                else:
                    gesture = Gesture.SWIPE_DOWN.value if dy > 0 else Gesture.SWIPE_UP.value
                self.hand_centers.clear()

        return gesture, confidence

    def _handle_gesture(self, gesture_name, landmarks, sensitivity, volume_step):
        """Handle action for a detected gesture (with cooldown)."""
        import time
        now = time.time() * 1000

        mapping = db.get_mapping(gesture_name)
        if not mapping or not mapping['enabled']:
            return
        cooldown = mapping['cooldown']
        if self.cooldown_until and now < self.cooldown_until:
            return

        action_type = mapping['action_type']
        action_value = mapping['action_value']

        if action_type == 'cursor':
            self._handle_cursor(landmarks, sensitivity)
            return

        success = self._execute_action(action_type, action_value, volume_step)
        self.cooldown_until = now + cooldown

        db.add_history(gesture_name, f"{action_type}:{action_value}", 1 if success else 0)
        self.action_executed.emit(f"{gesture_name} -> {action_type}", "Success" if success else "Failed")

    def _handle_cursor(self, landmarks, sensitivity):
        """Move cursor using index finger tip."""
        if not landmarks:
            return
        index_tip = landmarks[8]
        x = index_tip[0]
        y = index_tip[1]

        screen_w, screen_h = pyautogui.size()
        target_x = x * screen_w
        target_y = y * screen_h

        if self.smooth_x is None:
            self.smooth_x = target_x
            self.smooth_y = target_y
        else:
            alpha = self.smoothing_factor
            self.smooth_x = alpha * self.smooth_x + (1 - alpha) * target_x
            self.smooth_y = alpha * self.smooth_y + (1 - alpha) * target_y

        dx = (self.smooth_x - self.smooth_x_prev) * sensitivity if hasattr(self, 'smooth_x_prev') else 0
        dy = (self.smooth_y - self.smooth_y_prev) * sensitivity if hasattr(self, 'smooth_y_prev') else 0
        if hasattr(self, 'smooth_x_prev'):
            new_x = self.smooth_x_prev + dx
            new_y = self.smooth_y_prev + dy
            new_x = max(0, min(screen_w, new_x))
            new_y = max(0, min(screen_h, new_y))
            pyautogui.moveTo(new_x, new_y)
            self.smooth_x = new_x
            self.smooth_y = new_y
        else:
            pyautogui.moveTo(self.smooth_x, self.smooth_y)

        self.smooth_x_prev = self.smooth_x
        self.smooth_y_prev = self.smooth_y

    def _execute_action(self, action_type, action_value, volume_step):
        """Execute the action and return success boolean."""
        try:
            if action_type == 'media':
                if action_value == 'play_pause':
                    pyautogui.press('playpause')
                elif action_value == 'stop':
                    pyautogui.press('stop')
                return True

            elif action_type == 'volume':
                if self.volume_interface:
                    current = self.volume_interface.GetMasterVolumeLevelScalar()
                    if action_value == 'up':
                        new_vol = min(1.0, current + volume_step/100.0)
                    else:
                        new_vol = max(0.0, current - volume_step/100.0)
                    self.volume_interface.SetMasterVolumeLevelScalar(new_vol, None)
                else:
                    if action_value == 'up':
                        pyautogui.press('volumeup')
                    else:
                        pyautogui.press('volumedown')
                return True

            elif action_type == 'browser':
                webbrowser.open('https://www.google.com')
                return True

            elif action_type == 'app':
                app = db.get_app_by_gesture(gesture_name)
                if action_value and os.path.exists(action_value):
                    subprocess.Popen([action_value], shell=True)
                    return True
                else:
                    logger.warning("App path not found or not configured")
                    return False

            elif action_type == 'screenshot':
                screenshot = pyautogui.screenshot()
                folder = db.get_setting('screenshot_folder')
                if folder:
                    folder = os.path.expanduser(folder)
                    os.makedirs(folder, exist_ok=True)
                else:
                    folder = os.path.expanduser('~/Pictures')
                timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                filename = f"Screenshot_{timestamp}.png"
                filepath = os.path.join(folder, filename)
                screenshot.save(filepath)
                self.status_message.emit(f"Screenshot saved: {filepath}")
                return True

            return False
        except Exception as e:
            logger.error(f"Action execution failed: {e}")
            return False