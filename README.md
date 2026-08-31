# OnlyCams Gesture Control App

This is a desktop application that uses user's laptop camera to recognize hand gestures and
map them to system functions: mouse control, media control, volume control, taking
screenshots, opening a browser, or launching any suggested application.

**DEMO LINKS**--
https://drive.google.com/file/d/1xMYl7kO67Uef4o2NJNZ1kXQ1irIgghk_/view?usp=sharing
https://www.youtube.com/watch?v=WnBLphIQviE

Built with technologies, like: PyQt6, OpenCV, MediaPipe Hands, PyAutoGUI, and SQLite.

---

## Features

- **Mouse control** — point your index finger to move the cursor, with
  configurable sensitivity and smoothing.
- **Media control** — play/pause, next/previous track.
- **Volume control** — reliable step-based volume up/down (not confused
  with media keys).
- **Screenshots** — saved automatically to a `GestureControlScreenshots`
  folder in your user directory.
- **Custom applications** — assign any gesture to launch a program of
  your choice.
- **Swipe gestures** — left/right/up/down, detected from hand movement
  and prioritized over static hand poses.
- **Configurable timing** — hold time, cooldowns, and swipe sensitivity
  are all adjustable from the Settings tab, no code changes needed.
- **History log** — every triggered action is recorded with a timestamp
  in a local SQLite database.

## Requirements

- Python 3.11 (3.8–3.11 supported; MediaPipe 0.10.13 does not support
  the newer `mediapipe>=1.0` API used in this project's `mp.solutions.hands`
  calls, so do not upgrade past 0.10.x)
- A webcam
- Windows is the primary target for the media/volume key names used
  (`volumeup`, `volumedown`, `volumemute`, `playpause`, `nexttrack`,
  `prevtrack`). These may behave differently or not at all on macOS/Linux.

## Installation

1. Open a terminal in the project folder (the one containing `main.py`).
2. (Recommended) Create and activate a virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate        # Windows
   source venv/bin/activate     # macOS / Linux
   ```
3. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

## Running the application

```
python main.py
```

`main.py` is the entry point — it starts the Qt application and opens the
main window. Running `main_window.py` directly does nothing, since it only
defines the window class.

Once the window opens:

1. Go to the **Dashboard** tab.
2. Click **Start**. Allow camera access if your OS prompts for it.
3. Hold a hand up to the camera in view. The detected gesture name appears
   above the video preview.

Click **Stop** to release the camera, or just close the window.

## Project structure

```
gesture_control/
├── main.py            Entry point — starts the Qt app and main window
├── constants.py        Gesture/action enums, default mappings, tuning constants
├── database.py          SQLite helpers for mappings, settings, custom apps, history
├── main_window.py     PyQt6 GUI: Dashboard, Gesture Mapping, Applications, Settings, History
├── worker.py            CameraWorker: capture, MediaPipe detection, gesture logic, actions
├── requirements.txt
└── gesture_control.db  Created automatically on first run
```

## Default gesture mapping

| Gesture         | Default action           |
|-----------------|---------------------------|
| Open palm       | Play / Pause media        |
| Fist            | Mute / unmute              |
| Pointing (index)| Mouse control mode         |
| Peace sign      | Take screenshot            |
| Pinch           | Left click                 |
| Thumbs up       | Volume up                  |
| Thumbs down     | Volume down                |
| Swipe left      | Previous track             |
| Swipe right     | Next track                 |
| Swipe up        | Volume up                  |
| Swipe down      | Volume down                |

Every mapping can be changed in the **Gesture Mapping** tab. Changes apply
immediately to a running camera session — no restart needed.

## Adding a custom application

1. Go to the **Applications** tab.
2. Enter a name and browse to the executable, then click **Add / Update**.
3. Select the row you just added, choose the gesture to trigger it from
   the dropdown, and click **Assign**.
4. The corresponding gesture's action switches automatically to
   "Launch custom application" with that path attached.

## Settings reference

| Setting                    | Default | Notes |
|-----------------------------|---------|-------|
| Hold time before trigger    | 600 ms  | How long a static gesture must be held before it fires. Raise if actions trigger too easily. |
| Per-gesture cooldown        | 900 ms  | Minimum time between repeated firings of the same gesture. |
| Swipe threshold             | 0.13    | Normalized hand-movement distance (0–1) needed to register a swipe. Raise for stricter/more deliberate swipes. |
| Swipe cooldown              | 700 ms  | Minimum time between swipe triggers. |
| Camera index                | 0       | Change if you have multiple cameras. |
| Capture width / height      | 640×480 | Lower resolution reduces lag. |
| Process every Nth frame     | 3       | Detection runs on 1 out of every N frames; preview still shows every frame. Raise to reduce CPU load further. |
| Mouse sensitivity           | 1.8     | Multiplier applied to cursor movement while in mouse mode. |
| Mouse smoothing             | 0.4     | Higher = more responsive/less smoothed; lower = smoother but laggier. |

A static gesture must be released (hand returns to a neutral/no-hand state,
or changes to a different gesture) before it can trigger again — holding a
pose does not repeatedly fire the action.

## Troubleshooting

- **Window doesn't open / nothing happens** — make sure you ran
  `python main.py`, not `main_window.py`. Check the console output and the
  `gesture_control.log` file created next to `main.py` for errors.
- **"Could not open camera"** — another application may be using the
  webcam, or the camera index in Settings doesn't match your device. Try
  index 1 if you have more than one camera.
- **Gestures trigger too easily / too rarely** — adjust hold time and
  swipe threshold in Settings.
- **Volume/media keys don't do anything** — these rely on OS-level virtual
  key codes that are most reliable on Windows; behavior varies on other
  platforms.
- **App becomes unresponsive while adjusting settings** — settings changes
  are applied live via `reload_settings()`; if a running session doesn't
  pick them up, stop and start the camera again.
- **Crashes or errors** — the app is written to catch and log errors
  rather than crash outright; check `gesture_control.log` for the
  underlying exception if something isn't behaving as expected.
