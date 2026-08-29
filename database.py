
from __future__ import annotations

import logging
import sqlite3
import os
from contextlib import contextmanager
from datetime import datetime
from typing import Iterable

from constants import DEFAULT_GESTURE_ACTION_MAP, DEFAULT_SETTINGS, Gesture, ActionType

logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gesture_control.db")


@contextmanager
def _connect():
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist yet and seed defaults."""
    try:
        with _connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS gesture_mappings (
                    gesture TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    custom_app_path TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    gesture TEXT NOT NULL,
                    action TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_apps (
                    name TEXT PRIMARY KEY,
                    path TEXT NOT NULL
                )
                """
            )

            # Seed default gesture -> action mappings, per-gesture (so
            # upgrades that add a new gesture, like THREE_FINGERS, get a
            # row seeded into existing databases too, not just fresh ones).
            cur = conn.execute("SELECT gesture FROM gesture_mappings")
            existing_gestures = {row["gesture"] for row in cur.fetchall()}
            all_gesture_values = [g.value for g in Gesture if g != Gesture.NONE]
            missing_gestures = [
                (g, DEFAULT_GESTURE_ACTION_MAP.get(g, ActionType.NONE.value))
                for g in all_gesture_values
                if g not in existing_gestures
            ]
            if missing_gestures:
                conn.executemany(
                    "INSERT INTO gesture_mappings (gesture, action, custom_app_path) VALUES (?, ?, NULL)",
                    missing_gestures,
                )

            # Seed default settings only if missing (per-key, so upgrades
            # that add new settings don't clobber user changes).
            cur = conn.execute("SELECT key FROM settings")
            existing = {row["key"] for row in cur.fetchall()}
            missing = [(k, v) for k, v in DEFAULT_SETTINGS.items() if k not in existing]
            if missing:
                conn.executemany(
                    "INSERT INTO settings (key, value) VALUES (?, ?)", missing
                )
    except sqlite3.Error:
        logger.exception("Failed to initialize database")
        raise


def get_all_mappings() -> dict:
    """Returns {gesture_name: {"action": str, "custom_app_path": str|None}}"""
    try:
        with _connect() as conn:
            rows = conn.execute("SELECT gesture, action, custom_app_path FROM gesture_mappings").fetchall()
            return {r["gesture"]: {"action": r["action"], "custom_app_path": r["custom_app_path"]} for r in rows}
    except sqlite3.Error:
        logger.exception("Failed to read gesture mappings")
        return dict(DEFAULT_GESTURE_ACTION_MAP)


def set_mapping(gesture: str, action: str, custom_app_path: str | None = None) -> None:
    try:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO gesture_mappings (gesture, action, custom_app_path)
                VALUES (?, ?, ?)
                ON CONFLICT(gesture) DO UPDATE SET action=excluded.action,
                    custom_app_path=excluded.custom_app_path
                """,
                (gesture, action, custom_app_path),
            )
    except sqlite3.Error:
        logger.exception("Failed to set mapping for %s", gesture)

def get_all_settings() -> dict:
    try:
        with _connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            merged = dict(DEFAULT_SETTINGS)
            merged.update({r["key"]: r["value"] for r in rows})
            return merged
    except sqlite3.Error:
        logger.exception("Failed to read settings")
        return dict(DEFAULT_SETTINGS)


def get_setting(key: str, default: str | None = None) -> str | None:
    try:
        with _connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            if row is not None:
                return row["value"]
    except sqlite3.Error:
        logger.exception("Failed to read setting %s", key)
    return default if default is not None else DEFAULT_SETTINGS.get(key)


def set_setting(key: str, value: str) -> None:
    try:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                (key, str(value)),
            )
    except sqlite3.Error:
        logger.exception("Failed to write setting %s", key)


def set_settings_bulk(items: dict) -> None:
    try:
        with _connect() as conn:
            conn.executemany(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                [(k, str(v)) for k, v in items.items()],
            )
    except sqlite3.Error:
        logger.exception("Failed to bulk-write settings")

def get_custom_apps() -> dict:
    try:
        with _connect() as conn:
            rows = conn.execute("SELECT name, path FROM custom_apps").fetchall()
            return {r["name"]: r["path"] for r in rows}
    except sqlite3.Error:
        logger.exception("Failed to read custom apps")
        return {}


def set_custom_app(name: str, path: str) -> None:
    try:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO custom_apps (name, path) VALUES (?, ?)
                ON CONFLICT(name) DO UPDATE SET path=excluded.path
                """,
                (name, path),
            )
    except sqlite3.Error:
        logger.exception("Failed to write custom app %s", name)


def delete_custom_app(name: str) -> None:
    try:
        with _connect() as conn:
            conn.execute("DELETE FROM custom_apps WHERE name = ?", (name,))
    except sqlite3.Error:
        logger.exception("Failed to delete custom app %s", name)

def add_history(gesture: str, action: str) -> None:
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO history (timestamp, gesture, action) VALUES (?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), gesture, action),
            )
    except sqlite3.Error:
        logger.exception("Failed to write history entry")


def get_history(limit: int = 200) -> list:
    try:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT timestamp, gesture, action FROM history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.Error:
        logger.exception("Failed to read history")
        return []


def clear_history() -> None:
    try:
        with _connect() as conn:
            conn.execute("DELETE FROM history")
    except sqlite3.Error:
        logger.exception("Failed to clear history")
