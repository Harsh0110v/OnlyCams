from enum import Enum


class Gesture(str, Enum):


    NONE = "NONE"
    FIST = "FIST"
    OPEN_PALM = "OPEN_PALM"
    POINTING = "POINTING"
    PEACE = "PEACE"
    THUMBS_UP = "THUMBS_UP"
    THUMBS_DOWN = "THUMBS_DOWN"
    PINCH = "PINCH"
    THREE_FINGERS = "THREE_FINGERS"
    SWIPE_LEFT = "SWIPE_LEFT"
    SWIPE_RIGHT = "SWIPE_RIGHT"
    SWIPE_UP = "SWIPE_UP"
    SWIPE_DOWN = "SWIPE_DOWN"


SWIPE_GESTURES = {
    Gesture.SWIPE_LEFT,
    Gesture.SWIPE_RIGHT,
    Gesture.SWIPE_UP,
    Gesture.SWIPE_DOWN,
}

NON_ACTIONABLE_STATIC = {Gesture.NONE}


class ActionType(str, Enum):
    NONE = "none"
    MOUSE_MODE = "mouse_mode"       
    LEFT_CLICK = "left_click"
    RIGHT_CLICK = "right_click"
    DOUBLE_CLICK = "double_click"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "mute"
    PLAY_PAUSE = "play_pause"
    NEXT_TRACK = "next_track"
    PREV_TRACK = "prev_track"
    SCREENSHOT = "screenshot"
    OPEN_BROWSER = "open_browser"
    CUSTOM_APP = "custom_app"

ACTION_LABELS = {
    ActionType.NONE.value: "No action",
    ActionType.MOUSE_MODE.value: "Mouse control mode",
    ActionType.LEFT_CLICK.value: "Left click",
    ActionType.RIGHT_CLICK.value: "Right click",
    ActionType.DOUBLE_CLICK.value: "Double click",
    ActionType.VOLUME_UP.value: "Volume up",
    ActionType.VOLUME_DOWN.value: "Volume down",
    ActionType.MUTE.value: "Mute / unmute",
    ActionType.PLAY_PAUSE.value: "Play / Pause media",
    ActionType.NEXT_TRACK.value: "Next track",
    ActionType.PREV_TRACK.value: "Previous track",
    ActionType.SCREENSHOT.value: "Take screenshot",
    ActionType.OPEN_BROWSER.value: "Open browser",
    ActionType.CUSTOM_APP.value: "Launch custom application",
}
DEFAULT_GESTURE_ACTION_MAP = {
    Gesture.OPEN_PALM.value: ActionType.PLAY_PAUSE.value,
    Gesture.FIST.value: ActionType.MUTE.value,
    Gesture.PEACE.value: ActionType.SCREENSHOT.value,
    Gesture.THUMBS_UP.value: ActionType.VOLUME_UP.value,
    Gesture.THUMBS_DOWN.value: ActionType.VOLUME_DOWN.value,
    Gesture.POINTING.value: ActionType.MOUSE_MODE.value,
    Gesture.PINCH.value: ActionType.LEFT_CLICK.value,
    Gesture.THREE_FINGERS.value: ActionType.CUSTOM_APP.value,
    Gesture.SWIPE_LEFT.value: ActionType.PREV_TRACK.value,
    Gesture.SWIPE_RIGHT.value: ActionType.NEXT_TRACK.value,
    Gesture.SWIPE_UP.value: ActionType.VOLUME_UP.value,
    Gesture.SWIPE_DOWN.value: ActionType.VOLUME_DOWN.value,
}

HOLD_TIME_MS = 600         
GESTURE_COOLDOWN_MS = 900   
SWIPE_THRESHOLD = 0.13      
SWIPE_COOLDOWN_MS = 700     
SWIPE_WINDOW_MS = 500       
SWIPE_HISTORY_LEN = 12      

VOLUME_STEPS = 6
VOLUME_KEY_DELAY_S = 0.05

PROCESS_EVERY_N_FRAMES = 3  
CAPTURE_WIDTH = 640
CAPTURE_HEIGHT = 480
TARGET_FPS = 30

MOUSE_SENSITIVITY = 1.8      
                             
MOUSE_SMOOTHING_ALPHA = 0.4  
MOUSE_DEAD_ZONE = 0.0025     
MOUSE_ACTIVE_MARGIN_MIN = 0.02
MOUSE_ACTIVE_MARGIN_MAX = 0.45

PINCH_DISTANCE_THRESHOLD = 0.055

DEFAULT_SETTINGS = {
    "hold_time_ms": str(HOLD_TIME_MS),
    "gesture_cooldown_ms": str(GESTURE_COOLDOWN_MS),
    "swipe_threshold": str(SWIPE_THRESHOLD),
    "swipe_cooldown_ms": str(SWIPE_COOLDOWN_MS),
    "process_every_n_frames": str(PROCESS_EVERY_N_FRAMES),
    "capture_width": str(CAPTURE_WIDTH),
    "capture_height": str(CAPTURE_HEIGHT),
    "mouse_sensitivity": str(MOUSE_SENSITIVITY),
    "mouse_smoothing_alpha": str(MOUSE_SMOOTHING_ALPHA),
    "camera_index": "0",
    "mirror_preview": "1",
}
