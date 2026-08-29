from __future__ import annotations

import logging

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QThread, pyqtSlot
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QWidget,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QDoubleSpinBox,
    QSpinBox,
    QCheckBox,
    QFileDialog,
    QMessageBox,
    QStatusBar,
    QGroupBox,
)

import database
from constants import ACTION_LABELS, ActionType, Gesture
from worker import CameraWorker

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gesture Control")
        self.resize(1000, 700)

        self._thread: QThread | None = None
        self._worker: CameraWorker | None = None
        self._running = False

        try:
            database.init_db()
        except Exception:
            logger.exception("Database initialization failed")
            QMessageBox.critical(self, "Database Error",
                                  "Could not initialize the local database. "
                                  "The app will continue but settings/history may not persist.")

        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)

        tabs = QTabWidget()
        self.setCentralWidget(tabs)

        self._dashboard_tab = self._build_dashboard_tab()
        self._mapping_tab = self._build_mapping_tab()
        self._apps_tab = self._build_apps_tab()
        self._settings_tab = self._build_settings_tab()
        self._history_tab = self._build_history_tab()

        tabs.addTab(self._dashboard_tab, "Dashboard")
        tabs.addTab(self._mapping_tab, "Gesture Mapping")
        tabs.addTab(self._apps_tab, "Applications")
        tabs.addTab(self._settings_tab, "Settings")
        tabs.addTab(self._history_tab, "History")

        self._refresh_mapping_table()
        self._refresh_apps_table()
        self._load_three_finger_field()
        self._load_settings_into_form()
        self._refresh_history_table()

    def _build_dashboard_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self._video_label = QLabel("Camera preview will appear here")
        self._video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._video_label.setMinimumSize(640, 480)
        self._video_label.setStyleSheet("background-color: #202020; color: #aaaaaa;")
        layout.addWidget(self._video_label)

        info_row = QHBoxLayout()
        self._gesture_label = QLabel("Gesture: -")
        self._gesture_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        info_row.addWidget(self._gesture_label)
        info_row.addStretch(1)
        layout.addLayout(info_row)

        btn_row = QHBoxLayout()
        self._start_btn = QPushButton("Start")
        self._stop_btn = QPushButton("Stop")
        self._stop_btn.setEnabled(False)
        self._start_btn.clicked.connect(self._on_start_clicked)
        self._stop_btn.clicked.connect(self._on_stop_clicked)
        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._stop_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        return widget

    def _on_start_clicked(self):
        if self._running:
            return
        try:
            self._thread = QThread(self)
            self._worker = CameraWorker()
            self._worker.moveToThread(self._thread)

            self._thread.started.connect(self._worker.run)
            self._worker.frame_ready.connect(self._on_frame_ready)
            self._worker.gesture_detected.connect(self._on_gesture_detected)
            self._worker.action_triggered.connect(self._on_action_triggered)
            self._worker.status_message.connect(self._on_status_message)
            self._worker.error_occurred.connect(self._on_error)
            self._worker.finished.connect(self._thread.quit)

            self._thread.start()
            self._running = True
            self._start_btn.setEnabled(False)
            self._stop_btn.setEnabled(True)
            self._status_bar.showMessage("Starting camera...")
        except Exception:
            logger.exception("Failed to start camera worker")
            QMessageBox.critical(self, "Error", "Failed to start the camera worker. See logs for details.")

    def _on_stop_clicked(self):
        if not self._running or self._worker is None or self._thread is None:
            return
        self._worker.stop()
        self._thread.quit()
        self._thread.wait(2000)
        self._running = False
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        self._video_label.setText("Camera preview will appear here")
        self._status_bar.showMessage("Stopped")

    @pyqtSlot(np.ndarray)
    def _on_frame_ready(self, frame: np.ndarray):
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            bytes_per_line = ch * w
            qimg = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
            pixmap = QPixmap.fromImage(qimg).scaled(
                self._video_label.width(), self._video_label.height(),
                Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
            )
            self._video_label.setPixmap(pixmap)
        except Exception:
            logger.exception("Failed to render preview frame")

    @pyqtSlot(str)
    def _on_gesture_detected(self, gesture_name: str):
        self._gesture_label.setText(f"Gesture: {gesture_name}")

    @pyqtSlot(str, str)
    def _on_action_triggered(self, gesture_name: str, action_name: str):
        label = ACTION_LABELS.get(action_name, action_name)
        self._status_bar.showMessage(f"{gesture_name} -> {label}", 3000)
        self._refresh_history_table()

    @pyqtSlot(str)
    def _on_status_message(self, message: str):
        self._status_bar.showMessage(message, 3000)

    @pyqtSlot(str)
    def _on_error(self, message: str):
        self._status_bar.showMessage(f"Error: {message}", 5000)
        logger.error(message)
    def _build_mapping_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self._mapping_table = QTableWidget(0, 2)
        self._mapping_table.setHorizontalHeaderLabels(["Gesture", "Action"])
        self._mapping_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._mapping_table)

        btn_row = QHBoxLayout()
        save_btn = QPushButton("Save Mappings")
        save_btn.clicked.connect(self._save_mappings)
        reset_btn = QPushButton("Reload from Database")
        reset_btn.clicked.connect(self._refresh_mapping_table)
        btn_row.addWidget(save_btn)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        return widget

    def _refresh_mapping_table(self):
        mappings = database.get_all_mappings()
        gestures = [g for g in Gesture if g != Gesture.NONE]
        self._mapping_table.setRowCount(len(gestures))

        for row, gesture in enumerate(gestures):
            gesture_item = QTableWidgetItem(gesture.value)
            gesture_item.setFlags(gesture_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self._mapping_table.setItem(row, 0, gesture_item)

            combo = QComboBox()
            for action_value, label in ACTION_LABELS.items():
                combo.addItem(label, userData=action_value)
            current_action = mappings.get(gesture.value, {}).get("action", ActionType.NONE.value)
            idx = combo.findData(current_action)
            combo.setCurrentIndex(idx if idx >= 0 else 0)
            self._mapping_table.setCellWidget(row, 1, combo)

    def _save_mappings(self):
        try:
            for row in range(self._mapping_table.rowCount()):
                gesture_name = self._mapping_table.item(row, 0).text()
                combo: QComboBox = self._mapping_table.cellWidget(row, 1)
                action_value = combo.currentData()
                database.set_mapping(gesture_name, action_value)
            self._reload_worker_settings()
            self._status_bar.showMessage("Gesture mappings saved.", 3000)
        except Exception:
            logger.exception("Failed to save mappings")
            QMessageBox.warning(self, "Error", "Failed to save gesture mappings.")

    def _build_apps_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        quick_group = QGroupBox("Quick setup: hold up 3 fingers to launch an app")
        quick_form = QFormLayout(quick_group)
        quick_row = QHBoxLayout()
        self._three_finger_path_edit = QLineEdit()
        self._three_finger_path_edit.setPlaceholderText("Executable path")
        three_finger_browse_btn = QPushButton("Browse...")
        three_finger_browse_btn.clicked.connect(self._browse_three_finger_app_path)
        quick_row.addWidget(self._three_finger_path_edit)
        quick_row.addWidget(three_finger_browse_btn)
        quick_form.addRow("Application:", quick_row)
        three_finger_set_btn = QPushButton("Set")
        three_finger_set_btn.clicked.connect(self._set_three_finger_app)
        quick_form.addRow(three_finger_set_btn)
        layout.addWidget(quick_group)

        layout.addWidget(QLabel(
            "Or register an application below, then set the matching gesture's "
            "action to 'Launch custom application' in the Gesture Mapping tab, "
            "and pick this app's name in the Custom App column below."
        ))

        self._apps_table = QTableWidget(0, 3)
        self._apps_table.setHorizontalHeaderLabels(["Name", "Path", "Assigned Gesture"])
        self._apps_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._apps_table)

        form_row = QHBoxLayout()
        self._app_name_edit = QLineEdit()
        self._app_name_edit.setPlaceholderText("App name (e.g. Notepad)")
        self._app_path_edit = QLineEdit()
        self._app_path_edit.setPlaceholderText("Executable path")
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_app_path)
        add_btn = QPushButton("Add / Update")
        add_btn.clicked.connect(self._add_custom_app)
        form_row.addWidget(self._app_name_edit)
        form_row.addWidget(self._app_path_edit)
        form_row.addWidget(browse_btn)
        form_row.addWidget(add_btn)
        layout.addLayout(form_row)

        assign_row = QHBoxLayout()
        assign_row.addWidget(QLabel("Assign to gesture:"))
        self._app_gesture_combo = QComboBox()
        for gesture in Gesture:
            if gesture != Gesture.NONE:
                self._app_gesture_combo.addItem(gesture.value)
        assign_row.addWidget(self._app_gesture_combo)
        assign_btn = QPushButton("Assign")
        assign_btn.clicked.connect(self._assign_app_to_gesture)
        assign_row.addWidget(assign_btn)
        assign_row.addStretch(1)
        layout.addLayout(assign_row)

        return widget

    def _browse_three_finger_app_path(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select application")
        if path:
            self._three_finger_path_edit.setText(path)

    def _set_three_finger_app(self):
        path = self._three_finger_path_edit.text().strip()
        if not path:
            QMessageBox.warning(self, "Missing info", "Please choose an application path.")
            return
        try:
            database.set_custom_app("Three-Finger App", path)
            database.set_mapping(Gesture.THREE_FINGERS.value, ActionType.CUSTOM_APP.value, path)
            self._refresh_apps_table()
            self._refresh_mapping_table()
            self._reload_worker_settings()
            self._status_bar.showMessage("Three-finger gesture will now launch this application.", 3000)
        except Exception:
            logger.exception("Failed to set three-finger quick app")
            QMessageBox.warning(self, "Error", "Failed to set the three-finger application.")

    def _load_three_finger_field(self):
        mappings = database.get_all_mappings()
        info = mappings.get(Gesture.THREE_FINGERS.value, {})
        if info.get("action") == ActionType.CUSTOM_APP.value and info.get("custom_app_path"):
            self._three_finger_path_edit.setText(info["custom_app_path"])

    def _browse_app_path(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select application")
        if path:
            self._app_path_edit.setText(path)

    def _add_custom_app(self):
        name = self._app_name_edit.text().strip()
        path = self._app_path_edit.text().strip()
        if not name or not path:
            QMessageBox.warning(self, "Missing info", "Please provide both a name and a path.")
            return
        try:
            database.set_custom_app(name, path)
            self._refresh_apps_table()
            self._status_bar.showMessage(f"Saved application '{name}'.", 3000)
        except Exception:
            logger.exception("Failed to save custom app")
            QMessageBox.warning(self, "Error", "Failed to save the custom application.")

    def _assign_app_to_gesture(self):
        selected_rows = self._apps_table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.information(self, "Select an app", "Select an application row first.")
            return
        row = selected_rows[0].row()
        name = self._apps_table.item(row, 0).text()
        path = self._apps_table.item(row, 1).text()
        gesture = self._app_gesture_combo.currentText()
        try:
            database.set_mapping(gesture, ActionType.CUSTOM_APP.value, path)
            self._apps_table.setItem(row, 2, QTableWidgetItem(gesture))
            self._refresh_mapping_table()
            self._reload_worker_settings()
            self._status_bar.showMessage(f"Assigned '{name}' to gesture {gesture}.", 3000)
        except Exception:
            logger.exception("Failed to assign app to gesture")
            QMessageBox.warning(self, "Error", "Failed to assign the application.")

    def _refresh_apps_table(self):
        apps = database.get_custom_apps()
        mappings = database.get_all_mappings()
        path_to_gesture = {}
        for gesture_name, info in mappings.items():
            if info.get("action") == ActionType.CUSTOM_APP.value and info.get("custom_app_path"):
                path_to_gesture[info["custom_app_path"]] = gesture_name

        self._apps_table.setRowCount(len(apps))
        for row, (name, path) in enumerate(apps.items()):
            self._apps_table.setItem(row, 0, QTableWidgetItem(name))
            self._apps_table.setItem(row, 1, QTableWidgetItem(path))
            self._apps_table.setItem(row, 2, QTableWidgetItem(path_to_gesture.get(path, "")))
    def _build_settings_tab(self) -> QWidget:
        widget = QWidget()
        outer = QVBoxLayout(widget)

        timing_group = QGroupBox("Gesture Timing")
        timing_form = QFormLayout(timing_group)

        self._hold_time_spin = QSpinBox()
        self._hold_time_spin.setRange(100, 3000)
        self._hold_time_spin.setSuffix(" ms")
        timing_form.addRow("Hold time before trigger:", self._hold_time_spin)

        self._cooldown_spin = QSpinBox()
        self._cooldown_spin.setRange(100, 5000)
        self._cooldown_spin.setSuffix(" ms")
        timing_form.addRow("Per-gesture cooldown:", self._cooldown_spin)

        self._swipe_threshold_spin = QDoubleSpinBox()
        self._swipe_threshold_spin.setRange(0.03, 0.5)
        self._swipe_threshold_spin.setSingleStep(0.01)
        self._swipe_threshold_spin.setDecimals(2)
        timing_form.addRow("Swipe threshold (0-1):", self._swipe_threshold_spin)

        self._swipe_cooldown_spin = QSpinBox()
        self._swipe_cooldown_spin.setRange(100, 5000)
        self._swipe_cooldown_spin.setSuffix(" ms")
        timing_form.addRow("Swipe cooldown:", self._swipe_cooldown_spin)

        outer.addWidget(timing_group)

        perf_group = QGroupBox("Performance")
        perf_form = QFormLayout(perf_group)

        self._camera_index_spin = QSpinBox()
        self._camera_index_spin.setRange(0, 10)
        perf_form.addRow("Camera index:", self._camera_index_spin)

        self._capture_w_spin = QSpinBox()
        self._capture_w_spin.setRange(320, 1920)
        perf_form.addRow("Capture width:", self._capture_w_spin)

        self._capture_h_spin = QSpinBox()
        self._capture_h_spin.setRange(240, 1080)
        perf_form.addRow("Capture height:", self._capture_h_spin)

        self._process_every_n_spin = QSpinBox()
        self._process_every_n_spin.setRange(1, 10)
        perf_form.addRow("Process every Nth frame:", self._process_every_n_spin)

        self._mirror_checkbox = QCheckBox("Mirror preview (selfie view)")
        perf_form.addRow(self._mirror_checkbox)

        outer.addWidget(perf_group)

        mouse_group = QGroupBox("Mouse Control")
        mouse_form = QFormLayout(mouse_group)

        self._mouse_sensitivity_spin = QDoubleSpinBox()
        self._mouse_sensitivity_spin.setRange(0.2, 5.0)
        self._mouse_sensitivity_spin.setSingleStep(0.1)
        mouse_form.addRow("Sensitivity (higher = less hand movement needed):", self._mouse_sensitivity_spin)

        self._mouse_smoothing_spin = QDoubleSpinBox()
        self._mouse_smoothing_spin.setRange(0.05, 1.0)
        self._mouse_smoothing_spin.setSingleStep(0.05)
        mouse_form.addRow("Smoothing (higher = snappier):", self._mouse_smoothing_spin)

        outer.addWidget(mouse_group)

        save_btn = QPushButton("Save Settings")
        save_btn.clicked.connect(self._save_settings)
        outer.addWidget(save_btn)
        outer.addStretch(1)

        return widget

    def _load_settings_into_form(self):
        s = database.get_all_settings()
        self._hold_time_spin.setValue(int(s.get("hold_time_ms", 600)))
        self._cooldown_spin.setValue(int(s.get("gesture_cooldown_ms", 900)))
        self._swipe_threshold_spin.setValue(float(s.get("swipe_threshold", 0.13)))
        self._swipe_cooldown_spin.setValue(int(s.get("swipe_cooldown_ms", 700)))
        self._camera_index_spin.setValue(int(s.get("camera_index", 0)))
        self._capture_w_spin.setValue(int(s.get("capture_width", 640)))
        self._capture_h_spin.setValue(int(s.get("capture_height", 480)))
        self._process_every_n_spin.setValue(int(s.get("process_every_n_frames", 3)))
        self._mirror_checkbox.setChecked(str(s.get("mirror_preview", "1")) == "1")
        self._mouse_sensitivity_spin.setValue(float(s.get("mouse_sensitivity", 1.8)))
        self._mouse_smoothing_spin.setValue(float(s.get("mouse_smoothing_alpha", 0.4)))

    def _save_settings(self):
        try:
            values = {
                "hold_time_ms": self._hold_time_spin.value(),
                "gesture_cooldown_ms": self._cooldown_spin.value(),
                "swipe_threshold": self._swipe_threshold_spin.value(),
                "swipe_cooldown_ms": self._swipe_cooldown_spin.value(),
                "camera_index": self._camera_index_spin.value(),
                "capture_width": self._capture_w_spin.value(),
                "capture_height": self._capture_h_spin.value(),
                "process_every_n_frames": self._process_every_n_spin.value(),
                "mirror_preview": "1" if self._mirror_checkbox.isChecked() else "0",
                "mouse_sensitivity": self._mouse_sensitivity_spin.value(),
                "mouse_smoothing_alpha": self._mouse_smoothing_spin.value(),
            }
            database.set_settings_bulk(values)
            self._reload_worker_settings()
            self._status_bar.showMessage(
                "Settings saved. Camera/resolution changes apply next time you press Start.", 4000
            )
        except Exception:
            logger.exception("Failed to save settings")
            QMessageBox.warning(self, "Error", "Failed to save settings.")

    def _reload_worker_settings(self):
        if self._worker is not None and self._running:
            try:
                self._worker.reload_settings()
            except Exception:
                logger.exception("Failed to push settings to running worker")

    def _build_history_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self._history_table = QTableWidget(0, 3)
        self._history_table.setHorizontalHeaderLabels(["Timestamp", "Gesture", "Action"])
        self._history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._history_table)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self._refresh_history_table)
        clear_btn = QPushButton("Clear History")
        clear_btn.clicked.connect(self._clear_history)
        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        return widget

    def _refresh_history_table(self):
        try:
            rows = database.get_history(limit=300)
        except Exception:
            logger.exception("Failed to load history")
            rows = []
        self._history_table.setRowCount(len(rows))
        for row, entry in enumerate(rows):
            self._history_table.setItem(row, 0, QTableWidgetItem(entry.get("timestamp", "")))
            self._history_table.setItem(row, 1, QTableWidgetItem(entry.get("gesture", "")))
            action_label = ACTION_LABELS.get(entry.get("action", ""), entry.get("action", ""))
            self._history_table.setItem(row, 2, QTableWidgetItem(action_label))

    def _clear_history(self):
        reply = QMessageBox.question(
            self,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            database.clear_history()
            self._refresh_history_table()

    def closeEvent(self, event):
        try:
            if self._running:
                self._on_stop_clicked()
        except Exception:
            logger.exception("Error while stopping worker on close")
        event.accept()
