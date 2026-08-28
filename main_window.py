import sys
import os
import logging
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QCheckBox,
    QComboBox, QLineEdit, QFileDialog, QMessageBox,
    QStackedWidget, QListWidget, QListWidgetItem, QFormLayout,
    QSpinBox, QDoubleSpinBox, QGroupBox, QHeaderView,
    QApplication, QSizePolicy
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QPixmap, QImage, QFont, QColor

import cv2
import numpy as np
import database as db
from worker import CameraWorker

logger = logging.getLogger(__name__)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gesture Control Desktop")
        self.setMinimumSize(1000, 700)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.setMaximumWidth(200)
        self.sidebar.setFont(QFont("Segoe UI", 12))
        self.sidebar.addItem("📊 Dashboard")
        self.sidebar.addItem("🔄 Gesture Mapping")
        self.sidebar.addItem("📁 Applications")
        self.sidebar.addItem("⚙️ Settings")
        self.sidebar.addItem("📜 History")
        self.sidebar.currentRowChanged.connect(self.switch_page)
        main_layout.addWidget(self.sidebar)
        self.content_stack = QStackedWidget()
        main_layout.addWidget(self.content_stack)

        self.dashboard_page = self.create_dashboard_page()
        self.mapping_page = self.create_mapping_page()
        self.apps_page = self.create_apps_page()
        self.settings_page = self.create_settings_page()
        self.history_page = self.create_history_page()

        self.content_stack.addWidget(self.dashboard_page)
        self.content_stack.addWidget(self.mapping_page)
        self.content_stack.addWidget(self.apps_page)
        self.content_stack.addWidget(self.settings_page)
        self.content_stack.addWidget(self.history_page)


        self.worker = None
        self.worker_thread = None
        self.camera_running = False

        self.refresh_mapping_table()
        self.refresh_apps_table()
        self.refresh_history_table()
        self.load_settings_to_ui()

        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Ready")

        self.history_timer = QTimer()
        self.history_timer.timeout.connect(self.refresh_history_table)
        self.history_timer.start(30000)  # every 30 seconds

    def create_dashboard_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(15)

        status_layout = QHBoxLayout()
        self.status_label = QLabel("● Inactive")
        self.status_label.setStyleSheet("color: gray; font-weight: bold; font-size: 14px;")
        self.cam_status_label = QLabel("Camera: Not started")
        self.fps_label = QLabel("FPS: 0")
        status_layout.addWidget(self.status_label)
        status_layout.addStretch()
        status_layout.addWidget(self.cam_status_label)
        status_layout.addStretch()
        status_layout.addWidget(self.fps_label)
        layout.addLayout(status_layout)

        preview_layout = QHBoxLayout()

        preview_group = QGroupBox("Live Camera")
        preview_group_layout = QVBoxLayout()
        self.preview_label = QLabel()
        self.preview_label.setMinimumSize(640, 480)
        self.preview_label.setStyleSheet("border: 1px solid #888; background-color: #222;")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setText("Camera not started")
        preview_group_layout.addWidget(self.preview_label)
        preview_group.setLayout(preview_group_layout)
        preview_layout.addWidget(preview_group, stretch=3)

        info_group = QGroupBox("Gesture Info")
        info_layout = QVBoxLayout()
        self.gesture_label = QLabel("Current Gesture: None")
        self.gesture_label.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        self.confidence_label = QLabel("Confidence: 0%")
        self.action_label = QLabel("Last Action: None")
        info_layout.addWidget(self.gesture_label)
        info_layout.addWidget(self.confidence_label)
        info_layout.addWidget(self.action_label)
        info_layout.addStretch()

        btn_layout = QHBoxLayout()
        self.start_btn = QPushButton("▶ Start Gesture Control")
        self.start_btn.clicked.connect(self.start_camera)
        self.start_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        self.stop_btn = QPushButton("⏹ Stop Gesture Control")
        self.stop_btn.clicked.connect(self.stop_camera)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold;")
        btn_layout.addWidget(self.start_btn)
        btn_layout.addWidget(self.stop_btn)
        info_layout.addLayout(btn_layout)

        info_group.setLayout(info_layout)
        preview_layout.addWidget(info_group, stretch=1)
        layout.addLayout(preview_layout)

        recent_group = QGroupBox("Recent Actions")
        recent_layout = QVBoxLayout()
        self.recent_list = QTableWidget()
        self.recent_list.setColumnCount(3)
        self.recent_list.setHorizontalHeaderLabels(["Time", "Gesture", "Action"])
        self.recent_list.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.recent_list.setMaximumHeight(150)
        recent_layout.addWidget(self.recent_list)
        recent_group.setLayout(recent_layout)
        layout.addWidget(recent_group)

        return page

    def create_mapping_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        self.mapping_table = QTableWidget()
        self.mapping_table.setColumnCount(5)
        self.mapping_table.setHorizontalHeaderLabels(["Gesture", "Action Type", "Action Value", "Enabled", "Cooldown (ms)"])
        self.mapping_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.mapping_table)
        save_btn = QPushButton("Save Changes")
        save_btn.clicked.connect(self.save_mapping_changes)
        layout.addWidget(save_btn)

        return page

    def create_apps_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.apps_table = QTableWidget()
        self.apps_table.setColumnCount(5)
        self.apps_table.setHorizontalHeaderLabels(["ID", "Name", "Path", "Gesture", "Enabled"])
        self.apps_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.apps_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.apps_table)
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add Application")
        add_btn.clicked.connect(self.add_app)
        edit_btn = QPushButton("Edit Selected")
        edit_btn.clicked.connect(self.edit_app)
        delete_btn = QPushButton("Delete Selected")
        delete_btn.clicked.connect(self.delete_app)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_apps_table)
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(edit_btn)
        btn_layout.addWidget(delete_btn)
        btn_layout.addWidget(refresh_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        return page

    def create_settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.cam_index_spin = QSpinBox()
        self.cam_index_spin.setRange(0, 10)
        self.cam_index_spin.setToolTip("Camera index (usually 0 for built‑in webcam)")
        form.addRow("Camera Index:", self.cam_index_spin)

        self.conf_thresh_spin = QDoubleSpinBox()
        self.conf_thresh_spin.setRange(0.1, 1.0)
        self.conf_thresh_spin.setSingleStep(0.05)
        self.conf_thresh_spin.setToolTip("Minimum confidence to accept a gesture")
        form.addRow("Confidence Threshold:", self.conf_thresh_spin)

        self.cursor_sens_spin = QDoubleSpinBox()
        self.cursor_sens_spin.setRange(0.1, 5.0)
        self.cursor_sens_spin.setSingleStep(0.1)
        self.cursor_sens_spin.setToolTip("Mouse movement sensitivity (1.0 = normal)")
        form.addRow("Cursor Sensitivity:", self.cursor_sens_spin)

        self.volume_step_spin = QSpinBox()
        self.volume_step_spin.setRange(1, 20)
        self.volume_step_spin.setToolTip("Volume change percentage per gesture")
        form.addRow("Volume Step (%):", self.volume_step_spin)

        self.screenshot_folder_edit = QLineEdit()
        self.screenshot_folder_edit.setReadOnly(True)
        folder_btn = QPushButton("Browse...")
        folder_btn.clicked.connect(self.browse_screenshot_folder)
        folder_layout = QHBoxLayout()
        folder_layout.addWidget(self.screenshot_folder_edit)
        folder_layout.addWidget(folder_btn)
        form.addRow("Screenshot Folder:", folder_layout)

        save_settings_btn = QPushButton("Save Settings")
        save_settings_btn.clicked.connect(self.save_settings)
        form.addRow("", save_settings_btn)

        layout.addLayout(form)
        layout.addStretch()
        return page

    def create_history_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        self.history_table = QTableWidget()
        self.history_table.setColumnCount(4)
        self.history_table.setHorizontalHeaderLabels(["ID", "Timestamp", "Gesture", "Action"])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.history_table)

        btn_layout = QHBoxLayout()
        clear_btn = QPushButton("Clear History")
        clear_btn.clicked.connect(self.clear_history)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_history_table)
        btn_layout.addWidget(clear_btn)
        btn_layout.addWidget(refresh_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        return page

    def switch_page(self, index):
        self.content_stack.setCurrentIndex(index)

    def start_camera(self):
        if self.camera_running:
            return
        cam_index = int(db.get_setting("camera_index") or 0)
        self.worker_thread = QThread()
        self.worker = CameraWorker(camera_index=cam_index)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.start)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker.frame_ready.connect(self.update_preview)
        self.worker.gesture_updated.connect(self.update_gesture_info)
        self.worker.action_executed.connect(self.on_action_executed)
        self.worker.status_message.connect(self.status_bar.showMessage)
        self.worker.fps_updated.connect(self.update_fps)


        self.worker_thread.start()
        self.camera_running = True
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_label.setText("● Active")
        self.status_label.setStyleSheet("color: green; font-weight: bold; font-size: 14px;")
        self.cam_status_label.setText("Camera: Connected")
        self.status_bar.showMessage("Gesture control started")


        self.preview_label.setText("")

    def stop_camera(self):
        if not self.camera_running or not self.worker:
            return
        self.worker.stop()
        self.worker_thread.quit()
        self.worker_thread.wait()
        self.worker = None
        self.worker_thread = None
        self.camera_running = False
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status_label.setText("● Inactive")
        self.status_label.setStyleSheet("color: gray; font-weight: bold; font-size: 14px;")
        self.cam_status_label.setText("Camera: Stopped")
        self.preview_label.setText("Camera not started")
        self.preview_label.setPixmap(QPixmap())
        self.status_bar.showMessage("Gesture control stopped")
        self.fps_label.setText("FPS: 0")

    def closeEvent(self, event):
        """Ensure camera is stopped when window closes."""
        if self.camera_running:
            self.stop_camera()
        event.accept()

    def update_preview(self, frame):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        bytes_per_line = ch * w
        qt_img = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(qt_img)
        label_size = self.preview_label.size()
        scaled = pixmap.scaled(label_size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.preview_label.setPixmap(scaled)

    def update_gesture_info(self, gesture, confidence):
        self.gesture_label.setText(f"Current Gesture: {gesture}")
        self.confidence_label.setText(f"Confidence: {confidence*100:.1f}%")

    def update_fps(self, fps):
        self.fps_label.setText(f"FPS: {fps:.1f}")

    def on_action_executed(self, action_desc, status):
        self.action_label.setText(f"Last Action: {action_desc} ({status})")
        self.refresh_recent_actions()

    def refresh_recent_actions(self):
        history = db.get_recent_history(limit=10)
        self.recent_list.setRowCount(len(history))
        for i, row in enumerate(history):
            self.recent_list.setItem(i, 0, QTableWidgetItem(row['timestamp']))
            self.recent_list.setItem(i, 1, QTableWidgetItem(row['gesture']))
            self.recent_list.setItem(i, 2, QTableWidgetItem(row['action']))

    def refresh_mapping_table(self):
        mappings = db.get_all_mappings()
        self.mapping_table.setRowCount(len(mappings))
        for i, m in enumerate(mappings):
            self.mapping_table.setItem(i, 0, QTableWidgetItem(m['gesture']))
            self.mapping_table.setItem(i, 1, QTableWidgetItem(m['action_type']))
            self.mapping_table.setItem(i, 2, QTableWidgetItem(m['action_value'] or ''))
            chk = QCheckBox()
            chk.setChecked(bool(m['enabled']))
            self.mapping_table.setCellWidget(i, 3, chk)
            cooldown_item = QTableWidgetItem(str(m['cooldown']))
            self.mapping_table.setItem(i, 4, cooldown_item)

    def save_mapping_changes(self):
        for i in range(self.mapping_table.rowCount()):
            gesture_item = self.mapping_table.item(i, 0)
            if not gesture_item:
                continue
            gesture = gesture_item.text()
            action_type = self.mapping_table.item(i, 1).text()
            action_value = self.mapping_table.item(i, 2).text()
            enabled = self.mapping_table.cellWidget(i, 3).isChecked()
            cooldown = int(self.mapping_table.item(i, 4).text())
            db.update_mapping(gesture, action_type, action_value, enabled, cooldown)
        QMessageBox.information(self, "Success", "Mappings updated successfully.")
        self.refresh_mapping_table()

    def refresh_apps_table(self):
        apps = db.get_all_apps()
        self.apps_table.setRowCount(len(apps))
        for i, app in enumerate(apps):
            self.apps_table.setItem(i, 0, QTableWidgetItem(str(app['id'])))
            self.apps_table.setItem(i, 1, QTableWidgetItem(app['name']))
            self.apps_table.setItem(i, 2, QTableWidgetItem(app['path']))
            self.apps_table.setItem(i, 3, QTableWidgetItem(app['gesture'] or ''))
            chk = QCheckBox()
            chk.setChecked(bool(app['enabled']))
            self.apps_table.setCellWidget(i, 4, chk)

    def add_app(self):
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox
        dialog = QDialog(self)
        dialog.setWindowTitle("Add Application")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        name_edit = QLineEdit()
        path_edit = QLineEdit()
        path_edit.setReadOnly(True)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(lambda: self._browse_exe(path_edit))
        path_layout = QHBoxLayout()
        path_layout.addWidget(path_edit)
        path_layout.addWidget(browse_btn)
        gesture_combo = QComboBox()
        mappings = db.get_all_mappings()
        for m in mappings:
            gesture_combo.addItem(m['gesture'])
        form.addRow("Name:", name_edit)
        form.addRow("Executable Path:", path_layout)
        form.addRow("Assign Gesture:", gesture_combo)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name = name_edit.text().strip()
            path = path_edit.text().strip()
            gesture = gesture_combo.currentText()
            if not name or not path:
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            if not os.path.exists(path):
                QMessageBox.warning(self, "Error", "Executable not found.")
                return
            db.add_app(name, path, gesture)
            self.refresh_apps_table()
            self.status_bar.showMessage(f"Application '{name}' added.")

    def _browse_exe(self, line_edit):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Executable", "", "Executable files (*.exe);;All files (*)")
        if file_path:
            line_edit.setText(file_path)

    def edit_app(self):
        selected = self.apps_table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Error", "Please select an application to edit.")
            return
        app_id = int(self.apps_table.item(selected, 0).text())
        app_data = db.get_app_by_id(app_id)
        if not app_data:
            return
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit Application")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        name_edit = QLineEdit(app_data['name'])
        path_edit = QLineEdit(app_data['path'])
        path_edit.setReadOnly(True)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(lambda: self._browse_exe(path_edit))
        path_layout = QHBoxLayout()
        path_layout.addWidget(path_edit)
        path_layout.addWidget(browse_btn)
        gesture_combo = QComboBox()
        mappings = db.get_all_mappings()
        for m in mappings:
            gesture_combo.addItem(m['gesture'])
        gesture_combo.setCurrentText(app_data['gesture'] or '')
        form.addRow("Name:", name_edit)
        form.addRow("Executable Path:", path_layout)
        form.addRow("Assign Gesture:", gesture_combo)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name = name_edit.text().strip()
            path = path_edit.text().strip()
            gesture = gesture_combo.currentText()
            if not name or not path:
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            if not os.path.exists(path):
                QMessageBox.warning(self, "Error", "Executable not found.")
                return
            db.update_app(app_id, name, path, gesture)
            self.refresh_apps_table()
            self.status_bar.showMessage(f"Application '{name}' updated.")

    def delete_app(self):
        selected = self.apps_table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Error", "Please select an application to delete.")
            return
        app_id = int(self.apps_table.item(selected, 0).text())
        reply = QMessageBox.question(self, "Confirm Delete", "Are you sure you want to delete this application?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            db.delete_app(app_id)
            self.refresh_apps_table()
            self.status_bar.showMessage("Application deleted.")

    def load_settings_to_ui(self):
        settings = db.get_all_settings()
        self.cam_index_spin.setValue(int(db.get_setting("camera_index") or 0))
        self.conf_thresh_spin.setValue(float(db.get_setting("confidence_threshold") or 0.7))
        self.cursor_sens_spin.setValue(float(db.get_setting("cursor_sensitivity") or 1.0))
        self.volume_step_spin.setValue(int(db.get_setting("volume_step") or 5))
        folder = db.get_setting("screenshot_folder") or "~/Pictures/GestureScreenshots"
        self.screenshot_folder_edit.setText(os.path.expanduser(folder))

    def save_settings(self):
        db.set_setting("camera_index", str(self.cam_index_spin.value()))
        db.set_setting("confidence_threshold", str(self.conf_thresh_spin.value()))
        db.set_setting("cursor_sensitivity", str(self.cursor_sens_spin.value()))
        db.set_setting("volume_step", str(self.volume_step_spin.value()))
        db.set_setting("screenshot_folder", self.screenshot_folder_edit.text())
        QMessageBox.information(self, "Settings Saved", "Settings updated successfully.")
        self.status_bar.showMessage("Settings saved.")

    def browse_screenshot_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Screenshot Folder")
        if folder:
            self.screenshot_folder_edit.setText(folder)

    def refresh_history_table(self):
        history = db.get_recent_history(limit=100)
        self.history_table.setRowCount(len(history))
        for i, row in enumerate(history):
            self.history_table.setItem(i, 0, QTableWidgetItem(str(row['id'])))
            self.history_table.setItem(i, 1, QTableWidgetItem(row['timestamp']))
            self.history_table.setItem(i, 2, QTableWidgetItem(row['gesture']))
            self.history_table.setItem(i, 3, QTableWidgetItem(row['action']))

    def clear_history(self):
        reply = QMessageBox.question(self, "Clear History", "Delete all history entries?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            db.clear_history()
            self.refresh_history_table()
            self.refresh_recent_actions()
            self.status_bar.showMessage("History cleared.")
