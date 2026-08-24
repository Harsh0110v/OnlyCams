
from enum import Enum

class Gesture(Enum):
    OPEN_PALM = "OPEN_PALM"
    FIST = "FIST"
    THUMBS_UP = "THUMBS_UP"
    VICTORY = "VICTORY"
    POINT = "POINT"
    OK = "OK"
    SWIPE_UP = "SWIPE_UP"
    SWIPE_DOWN = "SWIPE_DOWN"
    SWIPE_LEFT = "SWIPE_LEFT"
    SWIPE_RIGHT = "SWIPE_RIGHT"
    NONE = "NONE"

DEFAULT_MAPPINGS = {
    "POINT": ("cursor", "", 0),
    "THUMBS_UP": ("media", "play_pause", 1000),
    "FIST": ("media", "stop", 1000),
    "SWIPE_UP": ("volume", "up", 500),
    "SWIPE_DOWN": ("volume", "down", 500),
    "VICTORY": ("browser", "", 2000),
    "OK": ("app", "", 1500),  
    "OPEN_PALM": ("screenshot", "", 1500),
}

DEFAULT_SETTINGS = {
    "camera_index": "0",
    "confidence_threshold": "0.7",
    "cursor_sensitivity": "1.0",
    "volume_step": "5",
    "screenshot_folder": "~/Pictures/GestureScreenshots",
}