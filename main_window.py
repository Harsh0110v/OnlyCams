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
