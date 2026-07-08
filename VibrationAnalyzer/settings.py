"""
settings.py — Persistent user settings management using a JSON file.
Reads/writes user-defined preferences that survive app restarts.
"""
import os
import json
from . import config

SETTINGS_FILE = os.path.join(config.APP_DIR, "user_settings.json")

_DEFAULTS = {
    "mqtt_broker": config.DEFAULT_MQTT_BROKER,
    "mqtt_port": config.DEFAULT_MQTT_PORT,
    "mqtt_topic": config.DEFAULT_MQTT_TOPIC,
    "mqtt_username": None,
    "mqtt_password": None,
    "accel_scale": config.DEFAULT_ACCEL_SCALE,
    "crc_type": config.DEFAULT_CRC_TYPE,
    "fft_size": 4096,
    "window_function": "Hanning",
    "fft_average": "None",
    "y_axis_unit": "g",
    "bearing_rpm": config.DEFAULT_RPM,
    "bearing_balls": config.DEFAULT_BALLS,
    "bearing_ball_diameter": config.DEFAULT_BALL_DIAMETER,
    "bearing_pitch_diameter": config.DEFAULT_PITCH_DIAMETER,
    "bearing_contact_angle": config.DEFAULT_CONTACT_ANGLE,
    "db_path": config.DEFAULT_DB_PATH,
    "theme": config.DEFAULT_THEME,
}


def load() -> dict:
    """Loads settings from JSON file, merging with defaults for missing keys."""
    if not os.path.exists(SETTINGS_FILE):
        return dict(_DEFAULTS)
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        # Merge: saved values take priority, defaults fill gaps
        merged = dict(_DEFAULTS)
        merged.update(saved)
        return merged
    except Exception:
        return dict(_DEFAULTS)


def save(settings: dict):
    """Writes the current settings dictionary to the JSON file."""
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)
    except Exception as e:
        print(f"Warning: Could not save settings: {e}")


def get(key: str, default=None):
    """Get a single setting value by key."""
    return load().get(key, default)


def set(key: str, value):
    """Set a single setting value and persist it."""
    s = load()
    s[key] = value
    save(s)
