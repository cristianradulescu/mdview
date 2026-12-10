"""Minimal Markdown viewer for GNOME: GTK4 + libadwaita + WebKitGTK."""

__version__ = "0.3.0"

import gi

# Before any module imports from gi.repository.
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")

APP_ID = "io.github.cristianradulescu.MdView"
PROJECT_URL = "https://github.com/cristianradulescu/mdview"
