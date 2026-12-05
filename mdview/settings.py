import os
import sys

from gi.repository import GLib


class Settings:
    """Tiny persisted settings store (no GSettings schema to install)."""

    def __init__(self):
        self.path = os.path.join(GLib.get_user_config_dir(), "mdview", "settings.ini")
        self.kf = GLib.KeyFile()
        try:
            self.kf.load_from_file(self.path, GLib.KeyFileFlags.NONE)
        except GLib.Error:
            pass

    def get(self, key, default):
        try:
            return self.kf.get_string("main", key)
        except GLib.Error:
            return default

    def set(self, key, value):
        self.kf.set_string("main", key, value)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        try:
            self.kf.save_to_file(self.path)
        except GLib.Error as e:
            print(f"mdview: could not save settings: {e.message}", file=sys.stderr)
