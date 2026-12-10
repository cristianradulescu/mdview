import os
import stat
import sys

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, WebKit

from . import APP_ID, PROJECT_URL, __version__
from .markdown import make_markdown
from .mermaid import MERMAID_JS, MERMAID_PATHS, MERMAID_WORLD
from .palette_dialog import PaletteDialog
from .palettes import (
    DEFAULT_FONT_SIZE,
    DEFAULT_PALETTE,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    PALETTES,
    is_dark,
)
from .settings import Settings
from .widgets import APP_CSS
from .window import MD_SUFFIXES, ViewerWindow

MAX_RECENT = 10
STDIN_MISSING = GLib.Bytes.new(b"**Standard input is not available.**")
# Settings key of the palette for the light (False) and dark (True) style.
PALETTE_SETTING = {False: "palette-light", True: "palette-dark"}
PAGE_WIDTHS = ("narrow", "wide")


def menu_label(text):
    """Menu labels treat "_" as a mnemonic marker; keep it literal."""
    return text.replace("_", "__")


class ViewerApp(Adw.Application):
    # Properties so the menu's size label can bind to them; "" = default font.
    font_family = GObject.Property(type=str, default="")
    font_size = GObject.Property(type=float, default=DEFAULT_FONT_SIZE)

    def __init__(self):
        # Command lines go to the running instance, with the caller's stdin.
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_OPEN | Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.add_main_option(
            "line",
            ord("l"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.INT,
            "Scroll to this line of the file, counted from 1",
            "LINE",
        )
        self.add_main_option(
            "window",
            ord("w"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.STRING,
            "Show the file in the window named NAME, opening it if it isn't open, "
            "without raising it if it is (for editor previews)",
            "NAME",
        )
        self.add_main_option(
            "focus",
            ord("f"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Bring the window to the front, also one that would only be updated",
            None,
        )
        self.set_option_context_parameter_string("[FILE…]")
        self.md = make_markdown()
        self.settings = Settings()
        # One palette per style, used while that style is on: {dark: key}.
        self.palettes = {}
        for dark, setting in PALETTE_SETTING.items():
            key = self.settings.get(setting, DEFAULT_PALETTE[dark])
            ok = key in PALETTES and is_dark(key) == dark
            self.palettes[dark] = key if ok else DEFAULT_PALETTE[dark]
        self.font_family = self.settings.get("font", "")
        try:
            size = float(self.settings.get("font-size", DEFAULT_FONT_SIZE))
        except ValueError:
            size = DEFAULT_FONT_SIZE
        self.font_size = min(max(size, MIN_FONT_SIZE), MAX_FONT_SIZE)
        # "narrow": a centered column of text; "wide": the whole window.
        self.page_width = self.settings.get("page-width", "narrow")
        if self.page_width not in PAGE_WIDTHS:
            self.page_width = "narrow"
        # Each line break in a paragraph kept, instead of joined with a space.
        self.md.options["breaks"] = self.settings.get("line-breaks", "true") == "true"
        self.recent_menu = Gio.Menu()
        self.mermaid = (None, None, None)  # (path, mtime, UserScript) once found

    def mermaid_script(self):
        """The Mermaid library as a script for the "mdview" world, or None if
        it isn't installed. Looked up on every render, so installing it and
        reloading is enough."""
        for root in MERMAID_PATHS:
            path = os.path.join(root, MERMAID_JS)
            try:
                mtime = os.stat(path).st_mtime
            except OSError:
                continue
            if self.mermaid[:2] != (path, mtime):
                try:
                    with open(path, encoding="utf-8") as f:
                        source = f.read()
                except (OSError, UnicodeDecodeError):
                    continue
                # Mermaid would draw on page load by itself, with its defaults.
                script = WebKit.UserScript.new_for_world(
                    source + "\n;mermaid.initialize({startOnLoad: false});",
                    WebKit.UserContentInjectedFrames.TOP_FRAME,
                    WebKit.UserScriptInjectionTime.END,
                    MERMAID_WORLD,
                    None,
                    None,
                )
                self.mermaid = (path, mtime, script)
            return self.mermaid[2]
        return None

    def do_startup(self):
        Adw.Application.do_startup(self)

        display = Gdk.Display.get_default()
        provider = Gtk.CssProvider()
        provider.load_from_string(APP_CSS)
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        # Running from the source tree: find the app icon in data/icons.
        # An installed copy finds it in the user's or system's icon theme.
        package = os.path.dirname(os.path.realpath(__file__))
        icons = os.path.join(os.path.dirname(package), "data", "icons")
        if os.path.isdir(icons):
            Gtk.IconTheme.get_for_display(display).add_search_path(icons)
        Gtk.Window.set_default_icon_name(APP_ID)

        # Light/dark style for this app only (never touches the desktop setting).
        style = self.settings.get("style", "follow")
        if style not in ("follow", "light", "dark"):
            style = "follow"
        self.apply_style(style)
        style_action = Gio.SimpleAction.new_stateful(
            "color-scheme", GLib.VariantType("s"), GLib.Variant.new_string(style)
        )
        style_action.connect("change-state", self.on_style_changed)
        self.add_action(style_action)
        Adw.StyleManager.get_default().connect("notify::dark", self.on_dark_changed)

        # Its state is always the palette of the current style.
        palette_action = Gio.SimpleAction.new_stateful(
            "palette", GLib.VariantType("s"), GLib.Variant.new_string(self.palette)
        )
        palette_action.connect("change-state", self.on_palette_changed)
        self.add_action(palette_action)

        width_action = Gio.SimpleAction.new_stateful(
            "page-width", GLib.VariantType("s"), GLib.Variant.new_string(self.page_width)
        )
        width_action.connect("change-state", self.on_page_width_changed)
        self.add_action(width_action)

        breaks_action = Gio.SimpleAction.new_stateful(
            "line-breaks", None, GLib.Variant.new_boolean(self.md.options["breaks"])
        )
        breaks_action.connect("change-state", self.on_line_breaks_changed)
        self.add_action(breaks_action)

        for name, callback in (
            ("about", self.show_about),
            ("shortcuts", self.show_shortcuts),
            ("quit", lambda *_: self.quit()),
            ("choose-palette", self.choose_palette),
            ("choose-font", self.choose_font),
            ("reset-font", self.reset_font),
            ("font-size-increase", lambda *_: self.step_font_size(1)),
            ("font-size-decrease", lambda *_: self.step_font_size(-1)),
            ("font-size-reset", lambda *_: self.step_font_size(0)),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        self.connect("notify::font-family", self.on_font_changed)
        self.connect("notify::font-size", self.on_font_changed)
        self.update_font_actions()
        no_recent = Gio.SimpleAction.new("no-recent", None)
        no_recent.set_enabled(False)
        self.add_action(no_recent)

        self.set_accels_for_action("win.open", ["<Ctrl>o"])
        self.set_accels_for_action("win.show-recent", ["<Ctrl><Shift>o"])
        self.set_accels_for_action("win.reload", ["<Ctrl>r", "F5"])
        self.set_accels_for_action("win.find", ["<Ctrl>f"])
        self.set_accels_for_action("win.find-next", ["<Ctrl>g"])
        self.set_accels_for_action("win.find-previous", ["<Ctrl><Shift>g"])
        self.set_accels_for_action("window.close", ["<Ctrl>w"])
        self.set_accels_for_action("app.quit", ["<Ctrl>q"])
        self.set_accels_for_action("app.shortcuts", ["<Ctrl>question"])
        self.set_accels_for_action(
            "app.font-size-increase", ["<Ctrl>plus", "<Ctrl>equal", "<Ctrl>KP_Add"]
        )
        self.set_accels_for_action("app.font-size-decrease", ["<Ctrl>minus", "<Ctrl>KP_Subtract"])
        self.set_accels_for_action("app.font-size-reset", ["<Ctrl>0", "<Ctrl>KP_0"])

        recent = Gtk.RecentManager.get_default()
        recent.connect("changed", lambda *_: self.update_recent_menu())
        self.update_recent_menu()

    def do_activate(self):
        ViewerWindow(self).present()

    def do_command_line(self, command_line):
        """`mdview [--line N] [--window NAME] [--focus] [FILE…]`: a window per
        argument; `-` reads stdin. Runs in the primary instance, also for a
        later `mdview` started elsewhere: GLib passes it that process's
        options, stdin and working folder.

        A file that is already open isn't opened again: its window is raised,
        or with --line only scrolled, so the editor that ran mdview keeps the
        focus. --window NAME shows its one file in the window of that name,
        which is opened if it isn't, and otherwise only updated. --focus
        raises the window in every case."""
        options = command_line.get_options_dict()
        line = options.lookup_value("line", GLib.VariantType("i"))
        line = line.get_int32() if line is not None else None
        name = options.lookup_value("window", GLib.VariantType("s"))
        name = name.get_string() if name is not None else None
        focus = options.contains("focus")
        args = command_line.get_arguments()[1:]
        if name is not None:
            if len(args) > 1:
                command_line.printerr_literal("mdview: --window takes one file\n")
                return 1
            self.show_in_named_window(name, args, command_line, line, focus)
            return 0
        if not args:
            self.activate()
        for arg in args:
            gfile = None if arg == "-" else command_line.create_file_for_arg(arg)
            win = self.window_for(gfile) if gfile else None
            # Reused for a --line: only scrolled, so the editor keeps the focus.
            present = win is None or line is None or focus
            if win is None:
                win = ViewerWindow(self)
                self.load_arg(win, gfile, command_line)
            self.show_window(win, line, present)
        return 0

    def show_in_named_window(self, name, args, command_line, line, focus):
        """--window NAME: the file goes to the window of that name. An open one
        is updated without being raised, unless --focus; a new one is shown."""
        win = self.named_window(name)
        new = win is None
        if new:
            win = ViewerWindow(self)
            win.window_name = name
        if args:
            gfile = None if args[0] == "-" else command_line.create_file_for_arg(args[0])
            if not (gfile and win.file and win.file.equal(gfile)):
                self.load_arg(win, gfile, command_line)
        self.show_window(win, line, new or focus)

    def load_arg(self, win, gfile, command_line):
        """Load a command-line file into win, or stdin when gfile is None."""
        if gfile:
            win.load(gfile)
        else:
            stdin = command_line.get_stdin()
            win.load_stream(stdin or Gio.MemoryInputStream.new_from_bytes(STDIN_MISSING))

    def show_window(self, win, line, present):
        if line is not None:
            win.show_line(line)
        if present:
            win.present()

    def do_open(self, files, _n, _hint):
        for f in files:
            win = self.window_for(f)
            if win is None:
                win = ViewerWindow(self)
                win.load(f)
            win.present()

    def named_window(self, name):
        """The open window named with --window NAME, if any. A closed window
        leaves get_windows(), and its name with it."""
        for win in self.get_windows():
            if isinstance(win, ViewerWindow) and win.window_name == name:
                return win
        return None

    def window_for(self, gfile):
        """The window showing gfile, the most recently used one if several are."""
        for win in self.get_windows():  # most recently focused first
            if isinstance(win, ViewerWindow) and win.file and win.file.equal(gfile):
                return win
        return None

    # --- style & palette ---------------------------------------------------
    @property
    def palette(self):
        """The palette in use: the dark style's or the light style's."""
        return self.palettes[Adw.StyleManager.get_default().get_dark()]

    def apply_style(self, style):
        Adw.StyleManager.get_default().set_color_scheme(
            {
                "follow": Adw.ColorScheme.DEFAULT,
                "light": Adw.ColorScheme.FORCE_LIGHT,
                "dark": Adw.ColorScheme.FORCE_DARK,
            }[style]
        )

    def on_style_changed(self, action, value):
        action.set_state(value)
        self.settings.set("style", value.get_string())
        self.apply_style(value.get_string())  # windows follow via notify::dark

    def on_dark_changed(self, *_):
        self.lookup_action("palette").set_state(GLib.Variant.new_string(self.palette))
        self.restyle_windows()

    def on_palette_changed(self, action, value):
        key = value.get_string()
        if key not in PALETTES:
            return
        dark = is_dark(key)  # saved for the style it belongs to
        self.palettes[dark] = key
        self.settings.set(PALETTE_SETTING[dark], key)
        action.set_state(GLib.Variant.new_string(self.palette))
        self.restyle_windows()

    def on_page_width_changed(self, action, value):
        width = value.get_string()
        if width not in PAGE_WIDTHS:
            return
        action.set_state(value)
        self.page_width = width
        self.settings.set("page-width", width)
        self.restyle_windows()

    def on_line_breaks_changed(self, action, value):
        action.set_state(value)
        self.md.options["breaks"] = value.get_boolean()
        self.settings.set("line-breaks", "true" if value.get_boolean() else "false")
        self.restyle_windows()

    def choose_palette(self, *_):
        PaletteDialog().present(self.get_active_window())

    # --- font --------------------------------------------------------------
    def step_font_size(self, step):
        """step > 0 larger, < 0 smaller, 0 back to the default."""
        size = self.font_size + step if step else DEFAULT_FONT_SIZE
        self.font_size = min(max(size, MIN_FONT_SIZE), MAX_FONT_SIZE)

    def choose_font(self, *_):
        win = self.get_active_window()
        initial = None
        if self.font_family:  # None if that font was uninstalled meanwhile
            initial = win.get_pango_context().get_font_map().get_family(self.font_family)
        Gtk.FontDialog(title="Choose Font").choose_family(win, initial, None, self.on_font_chosen)

    def on_font_chosen(self, dialog, result):
        try:
            self.font_family = dialog.choose_family_finish(result).get_name()
        except GLib.Error:
            pass  # dialog cancelled

    def reset_font(self, *_):
        self.font_family = ""

    def update_font_actions(self):
        size = self.font_size
        self.lookup_action("font-size-increase").set_enabled(size < MAX_FONT_SIZE)
        self.lookup_action("font-size-decrease").set_enabled(size > MIN_FONT_SIZE)
        self.lookup_action("font-size-reset").set_enabled(size != DEFAULT_FONT_SIZE)
        self.lookup_action("reset-font").set_enabled(bool(self.font_family))

    def on_font_changed(self, *_):
        self.settings.set("font", self.font_family)
        self.settings.set("font-size", f"{self.font_size:g}")
        self.update_font_actions()
        self.restyle_windows()

    def restyle_windows(self, *_):
        for win in self.get_windows():
            if isinstance(win, ViewerWindow):
                win.restyle()

    # --- recent files ------------------------------------------------------
    def update_recent_menu(self):
        items = []
        for info in Gtk.RecentManager.get_default().get_items():
            uri = info.get_uri()
            if (
                uri.endswith(MD_SUFFIXES) or info.get_mime_type() == "text/markdown"
            ) and info.exists():
                items.append(info)
        items.sort(key=lambda i: i.get_modified().to_unix(), reverse=True)

        self.recent_menu.remove_all()
        section = Gio.Menu()
        for info in items[:MAX_RECENT]:
            item = Gio.MenuItem.new(menu_label(info.get_display_name()), None)
            item.set_action_and_target_value(
                "win.open-recent", GLib.Variant.new_string(info.get_uri())
            )
            section.append_item(item)
        if not items:
            section.append("No Recent Files", "app.no-recent")
        self.recent_menu.append_section("Recent Files", section)

    # --- dialogs -----------------------------------------------------------
    def show_about(self, *_):
        Adw.AboutDialog(
            application_name="Markdown Viewer",
            application_icon=APP_ID,
            version=__version__,
            comments="A minimal Markdown viewer for GNOME",
            website=PROJECT_URL,
            issue_url=f"{PROJECT_URL}/issues",
        ).present(self.get_active_window())

    def show_shortcuts(self, *_):
        dialog = Adw.ShortcutsDialog()
        for title, items in (
            (
                "Document",
                (
                    ("Open a File", "win.open"),
                    ("Open a Recent File", "win.show-recent"),
                    ("Reload", "win.reload"),
                    ("Scroll Down", None, "j"),
                    ("Scroll Up", None, "k"),
                    ("Go to Top", None, "g"),
                    ("Go to Bottom", None, "<Shift>g"),
                ),
            ),
            (
                "Find",
                (
                    ("Find", None, "<Ctrl>f slash"),
                    ("Next Match", None, "<Ctrl>g n"),
                    ("Previous Match", None, "<Shift><Ctrl>g <Shift>n"),
                    ("Close Find Bar", None, "Escape"),
                ),
            ),
            (
                "Text Size",
                (
                    ("Larger Text", "app.font-size-increase"),
                    ("Smaller Text", "app.font-size-decrease"),
                    ("Reset Text Size", "app.font-size-reset"),
                ),
            ),
            (
                "General",
                (
                    ("Main Menu", None, "F10"),
                    ("Keyboard Shortcuts", "app.shortcuts"),
                    ("Close Window", "window.close"),
                    ("Quit", "app.quit"),
                ),
            ),
        ):
            section = Adw.ShortcutsSection(title=title)
            for entry in items:
                if entry[1]:
                    section.add(Adw.ShortcutsItem.new_from_action(entry[0], entry[1]))
                else:
                    section.add(Adw.ShortcutsItem.new(entry[0], entry[2]))
            dialog.add(section)
        dialog.present(self.get_active_window())


def stdin_has_input():
    """Whether stdin is piped (`curl … | mdview`) or a redirected file
    (`mdview < notes.md`). Not a terminal, and not /dev/null, which is what an
    app launched from the desktop gets."""
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError, AttributeError):
        return False
    return stat.S_ISFIFO(mode) or stat.S_ISREG(mode)


def main():
    argv = sys.argv[:]
    if len(argv) == 1 and stdin_has_input():
        argv.append("-")
    return ViewerApp().run(argv)
