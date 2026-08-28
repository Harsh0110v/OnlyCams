import sqlite3
import os
from constants import DEFAULT_MAPPINGS, DEFAULT_SETTINGS
import logging

logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.getenv('APPDATA', os.path.expanduser('~')), 'GestureControl', 'gesture.db')

def get_connection():
    """Return a connection to the database, creating tables if needed."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Create tables and insert default data if empty."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS mappings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            gesture TEXT UNIQUE,
            action_type TEXT,
            action_value TEXT,
            enabled INTEGER DEFAULT 1,
            cooldown INTEGER DEFAULT 1000
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            path TEXT,
            gesture TEXT,
            enabled INTEGER DEFAULT 1
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            gesture TEXT,
            action TEXT,
            success INTEGER
        )
    ''')
    cur.execute("SELECT COUNT(*) FROM mappings")
    if cur.fetchone()[0] == 0:
        for gesture, (act_type, act_val, cooldown) in DEFAULT_MAPPINGS.items():
            cur.execute(
                "INSERT INTO mappings (gesture, action_type, action_value, cooldown) VALUES (?,?,?,?)",
                (gesture, act_type, act_val, cooldown)
            )

    cur.execute("SELECT COUNT(*) FROM settings")
    if cur.fetchone()[0] == 0:
        for key, val in DEFAULT_SETTINGS.items():
            cur.execute("INSERT INTO settings (key, value) VALUES (?,?)", (key, val))

    conn.commit()
    conn.close()
    logger.info("Database initialized at %s", DB_PATH)


def get_mapping(gesture):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM mappings WHERE gesture = ?", (gesture,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def get_all_mappings():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM mappings ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_mapping(gesture, action_type=None, action_value=None, enabled=None, cooldown=None):
    conn = get_connection()
    cur = conn.cursor()
    updates = []
    params = []
    if action_type is not None:
        updates.append("action_type = ?"); params.append(action_type)
    if action_value is not None:
        updates.append("action_value = ?"); params.append(action_value)
    if enabled is not None:
        updates.append("enabled = ?"); params.append(1 if enabled else 0)
    if cooldown is not None:
        updates.append("cooldown = ?"); params.append(cooldown)
    params.append(gesture)
    cur.execute(f"UPDATE mappings SET {', '.join(updates)} WHERE gesture = ?", params)
    conn.commit()
    conn.close()

def get_app_by_gesture(gesture):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM applications WHERE gesture = ? AND enabled = 1", (gesture,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def get_all_apps():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM applications ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_app(name, path, gesture):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO applications (name, path, gesture) VALUES (?,?,?)", (name, path, gesture))
    conn.commit()
    conn.close()

def update_app(app_id, name=None, path=None, gesture=None, enabled=None):
    conn = get_connection()
    cur = conn.cursor()
    updates = []; params = []
    if name is not None:
        updates.append("name = ?"); params.append(name)
    if path is not None:
        updates.append("path = ?"); params.append(path)
    if gesture is not None:
        updates.append("gesture = ?"); params.append(gesture)
    if enabled is not None:
        updates.append("enabled = ?"); params.append(1 if enabled else 0)
    params.append(app_id)
    cur.execute(f"UPDATE applications SET {', '.join(updates)} WHERE id = ?", params)
    conn.commit()
    conn.close()

def delete_app(app_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    conn.commit()
    conn.close()

def get_setting(key):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None

def set_setting(key, value):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, value))
    conn.commit()
    conn.close()

def add_history(gesture, action, success=1):
    from datetime import datetime
    conn = get_connection()
    cur = conn.cursor()
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO history (timestamp, gesture, action, success) VALUES (?,?,?,?)",
                (ts, gesture, action, success))
    conn.commit()
    conn.close()

def get_recent_history(limit=50):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM history ORDER BY timestamp DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def clear_history():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM history")
    conn.commit()
    conn.close()

def get_app_by_id(app_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM applications WHERE id = ?", (app_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def get_all_settings():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT key, value FROM settings")
    rows = cur.fetchall()
    conn.close()
    return {row['key']: row['value'] for row in rows}
