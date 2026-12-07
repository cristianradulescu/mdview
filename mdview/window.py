import os
import sys

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit

from .mermaid import (
    MERMAID_DOCS,
    MERMAID_INSTALL,
    MERMAID_PENDING_CSS,
    MERMAID_RUN,
    MERMAID_SHOW_SOURCE,
    MERMAID_WORLD,
    has_mermaid,
)
from .palettes import page_colors, page_css
from .widgets import FontSizeRow, ThemeSelector

MD_PATTERNS = ("*.md", "*.markdown", "*.mdown", "*.mkd")
MD_SUFFIXES = tuple(p[1:] for p in MD_PATTERNS)

# Text read from stdin has no file: it is shown as this, at this page URI.
STDIN_TITLE = "Standard Input"
STDIN_URI = "about:blank"

# Link schemes handed to the desktop (browser, mail client).
EXTERNAL_SCHEMES = ("http", "https", "mailto")
# Extra layer on top of the policy handler: no plugins, forms or <base>.
PAGE_CSP = "object-src 'none'; form-action 'none'; base-uri 'none'"

# Vim-style scrolling: key to the script that scrolls the page.
SCROLL_KEYS = {
    Gdk.KEY_j: "scrollBy(0, 60)",
    Gdk.KEY_k: "scrollBy(0, -60)",
    Gdk.KEY_g: "scrollTo(0, 0)",
    Gdk.KEY_G: "scrollTo(0, document.documentElement.scrollHeight)",
}
# Shift is left out: it is part of G.
SCROLL_KEY_BLOCKERS = (
    Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK
)


class ViewerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(
            application=app, default_width=900, default_height=1000, title="Markdown Viewer"
        )
        self.md = app.md
        self.file = None
        self.text = None  # the document read from stdin, when there's no file
        self.reading = None  # the stdin read in progress, if any
        self.monitor = None
        self.reload_pending = False

        for name, callback, ptype in (
            ("open", lambda *_: self.choose_file(), None),
            ("open-recent", self.on_open_recent, GLib.VariantType("s")),
            ("reload", lambda *_: self.reload_keep_scroll(), None),
        ):
            action = Gio.SimpleAction.new(name, ptype)
            action.connect("activate", callback)
            self.add_action(action)
        self.lookup_action("reload").set_enabled(False)

        header = Adw.HeaderBar()

        # Left: "Open" split button; its dropdown lists recent documents.
        open_btn = Adw.SplitButton(
            label="_Open",
            use_underline=True,
            action_name="win.open",
            menu_model=app.recent_menu,
            tooltip_text="Open a File (Ctrl+O)",
            dropdown_tooltip="Recent Files",
        )
        header.pack_start(open_btn)

        # Center: document name with its folder underneath.
        self.title = Adw.WindowTitle(title="Markdown Viewer")
        header.set_title_widget(self.title)

        # Right: main menu with the style selector, palette and font.
        menu_btn = Gtk.MenuButton(
            icon_name="open-menu-symbolic",
            tooltip_text="Main Menu",
            primary=True,
            popover=self.build_main_menu(),
        )
        header.pack_end(menu_btn)

        # Documents may come from anywhere: scripts in their markup never run.
        # The app's own evaluate_javascript() calls still work with this off.
        web_settings = WebKit.Settings(enable_javascript_markup=False)
        self.web = WebKit.WebView(vexpand=True, settings=web_settings)
        self.web.connect("decide-policy", self.on_decide_policy)
        self.web.connect("load-changed", self.on_load_changed)
        self.expect_load = False  # set by render(), lets that one load through
        self.scroll_to = 0  # restored once the rendered page finishes loading
        self.mermaid = None  # the library's UserScript, if this page has diagrams
        self.load_serial = 0  # tells a finished Mermaid run whether its page is current

        self.mermaid_banner = Adw.Banner(
            title="Mermaid is not installed, so diagrams are shown as source",
            button_label="How to Install",
        )
        self.mermaid_banner.connect("button-clicked", lambda *_: self.show_mermaid_help())

        empty = Adw.StatusPage(
            icon_name="text-x-generic-symbolic",
            title="Open a Markdown File",
            description="Press Ctrl+O or pick a recent file",
        )
        empty_btn = Gtk.Button(
            label="_Open…",
            use_underline=True,
            action_name="win.open",
            halign=Gtk.Align.CENTER,
            css_classes=["pill", "suggested-action"],
        )
        empty.set_child(empty_btn)

        reading = Adw.StatusPage(title="Reading Standard Input")
        reading.set_paintable(Adw.SpinnerPaintable(widget=reading))

        self.stack = Gtk.Stack()
        self.stack.add_named(empty, "empty")
        self.stack.add_named(reading, "reading")
        self.stack.add_named(self.web, "doc")

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.add_top_bar(self.mermaid_banner)
        view.set_content(self.stack)
        self.set_content(view)
        self.update_web_background()

        # Capture phase, so the keys work wherever the focus is in the window,
        # not only once the page has been clicked.
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key_pressed)
        self.add_controller(keys)

    def build_main_menu(self):
        menu = Gio.Menu()

        theme = Gio.Menu()
        item = Gio.MenuItem.new(None, None)
        item.set_attribute_value("custom", GLib.Variant.new_string("theme"))
        theme.append_item(item)
        theme.append("_Palette…", "app.choose-palette")
        menu.append_section(None, theme)

        font = Gio.Menu()
        item = Gio.MenuItem.new(None, None)
        item.set_attribute_value("custom", GLib.Variant.new_string("font-size"))
        font.append_item(item)
        font.append("_Font…", "app.choose-font")
        font.append("Use _Default Font", "app.reset-font")
        menu.append_section(None, font)

        width = Gio.Menu()
        width.append("_Narrow Text", "app.page-width::narrow")
        width.append("_Wide Text", "app.page-width::wide")
        menu.append_section(None, width)

        doc = Gio.Menu()
        doc.append("_Reload", "win.reload")
        menu.append_section(None, doc)

        app = Gio.Menu()
        app.append("_Keyboard Shortcuts", "app.shortcuts")
        app.append("_About Markdown Viewer", "app.about")
        menu.append_section(None, app)

        popover = Gtk.PopoverMenu.new_from_model(menu)
        popover.add_child(ThemeSelector(), "theme")
        popover.add_child(FontSizeRow(self.get_application()), "font-size")
        return popover

    # --- styling -----------------------------------------------------------
    def update_web_background(self):
        """Match the WebView's own background to the page so reloads and
        palette changes don't flash white."""
        app = self.get_application()
        bg, _ = page_colors(app.palette)
        rgba = Gdk.RGBA()
        rgba.parse(bg)
        self.web.set_background_color(rgba)

    def restyle(self):
        self.update_web_background()
        if self.has_document():
            self.reload_keep_scroll()

    # --- opening -----------------------------------------------------------
    def choose_file(self):
        filt = Gtk.FileFilter(name="Markdown")
        for p in MD_PATTERNS:
            filt.add_pattern(p)
        filt.add_mime_type("text/markdown")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filt)
        dialog = Gtk.FileDialog(title="Open Markdown", filters=filters)
        if self.file and self.file.get_parent():
            dialog.set_initial_folder(self.file.get_parent())
        dialog.open(self, None, self.on_open_done)

    def on_open_done(self, dialog, result):
        try:
            self.load(dialog.open_finish(result))
        except GLib.Error:
            pass  # dialog cancelled

    def on_open_recent(self, _action, param):
        self.load(Gio.File.new_for_uri(param.get_string()))

    def has_document(self):
        return self.file is not None or self.text is not None

    def page_uri(self):
        """Base URI of the rendered page: the file's, so relative links and
        images resolve; text from stdin has nothing to resolve against."""
        return self.file.get_uri() if self.file else STDIN_URI

    def set_document(self, gfile, text):
        self.file = gfile
        self.text = text
        self.reading = None
        if self.monitor:
            self.monitor.cancel()
            self.monitor = None

    def show_title(self, name, folder):
        self.set_title(name)
        self.title.set_title(name)
        self.title.set_subtitle(folder)

    def load(self, gfile):
        self.set_document(gfile, None)
        # Monitoring a file actually watches its directory, so atomic saves
        # (write temp + rename, as Neovim and most editors do) are caught too.
        self.monitor = gfile.monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.monitor.connect("changed", self.on_file_changed)

        parent = gfile.get_parent()
        folder = (parent.get_path() or parent.get_uri()) if parent else ""
        home = GLib.get_home_dir()
        if folder == home or folder.startswith(home + os.sep):
            folder = "~" + folder[len(home) :]
        self.show_title(gfile.get_basename(), folder)

        Gtk.RecentManager.get_default().add_item(gfile.get_uri())
        self.lookup_action("reload").set_enabled(True)
        self.stack.set_visible_child_name("doc")
        self.render(0)

    def load_stream(self, stream):
        """Show the Markdown read from stream (the stdin of `mdview -`, or of
        `curl … | mdview`), once it ends. It can't be reloaded or watched."""
        self.set_document(None, None)
        self.show_title(STDIN_TITLE, "")
        self.lookup_action("reload").set_enabled(False)
        self.stack.set_visible_child_name("reading")
        out = Gio.MemoryOutputStream.new_resizable()
        self.reading = out
        flags = Gio.OutputStreamSpliceFlags.CLOSE_SOURCE | Gio.OutputStreamSpliceFlags.CLOSE_TARGET
        out.splice_async(stream, flags, GLib.PRIORITY_DEFAULT, None, self.on_stream_read)

    def on_stream_read(self, out, result):
        try:
            out.splice_finish(result)
            text = (out.steal_as_bytes().get_data() or b"").decode("utf-8", errors="replace")
        except GLib.Error as e:
            text = f"**Could not read standard input:** {e.message}"
        if self.reading is not out:
            return  # another document was opened meanwhile
        self.set_document(None, text)
        self.stack.set_visible_child_name("doc")
        self.render(0)

    # --- rendering ---------------------------------------------------------
    def render(self, scroll_y):
        text = self.text
        if self.file:
            try:
                _, data, _ = self.file.load_contents(None)
                text = data.decode("utf-8", errors="replace")
            except GLib.Error as e:
                text = f"**Could not read file:** {e.message}"
        tokens = self.md.parse(text)
        body = self.md.renderer.render(tokens, self.md.options, {})
        app = self.get_application()
        css = page_css(app.palette, app.font_family, app.font_size, app.page_width == "wide")
        diagrams = has_mermaid(tokens)
        self.mermaid = app.mermaid_script() if diagrams else None
        self.mermaid_banner.set_revealed(diagrams and not self.mermaid)
        # The library loads with the page, and only on pages with diagrams.
        scripts = self.web.get_user_content_manager()
        scripts.remove_all_scripts()
        if self.mermaid:
            scripts.add_script(self.mermaid)
            css += MERMAID_PENDING_CSS
        html = (
            f"<!doctype html><html><head><meta charset='utf-8'>"
            f'<meta http-equiv="Content-Security-Policy" content="{PAGE_CSP}">'
            f"<style>{css}</style></head><body>{body}</body></html>"
        )
        self.scroll_to = scroll_y
        self.expect_load = True
        self.load_serial += 1
        self.web.load_html(html, self.page_uri())

    def on_load_changed(self, web, event):
        if event != WebKit.LoadEvent.FINISHED:
            return
        if self.mermaid:
            self.run_mermaid()
        elif self.scroll_to:
            script = f"scrollTo(0, {int(self.scroll_to)})"
            web.evaluate_javascript(script, -1, None, None, None, None, None)
        self.scroll_to = 0

    def run_mermaid(self):
        """Draw the page's diagrams, then restore the scroll position (the
        diagrams change the page height). The library was injected into the
        "mdview" script world by render(), apart from anything in the page."""
        dark = Adw.StyleManager.get_default().get_dark()
        args = GLib.Variant(
            "a{sv}",
            {
                "theme": GLib.Variant.new_string("dark" if dark else "default"),
                "y": GLib.Variant.new_double(self.scroll_to),
            },
        )
        self.web.call_async_javascript_function(
            MERMAID_RUN,
            -1,
            args,
            MERMAID_WORLD,
            None,
            None,
            self.on_mermaid_done,
            self.load_serial,
        )

    def on_mermaid_done(self, web, result, serial):
        try:
            web.call_async_javascript_function_finish(result)
        except GLib.Error as e:
            self.mermaid_failed(serial, e)

    def mermaid_failed(self, serial, error):
        if serial != self.load_serial:
            return  # the page was replaced while diagrams were drawing
        print(f"mdview: Mermaid failed: {error.message}", file=sys.stderr)
        # Show the source rather than leave the blocks hidden.
        self.web.evaluate_javascript(MERMAID_SHOW_SOURCE, -1, None, None, None, None, None)

    def show_mermaid_help(self):
        command = Gtk.Label(
            label=MERMAID_INSTALL,
            wrap=True,
            css_classes=["monospace", "card", "command"],
            margin_top=6,
        )
        dialog = Adw.AlertDialog(
            heading="Install Mermaid",
            body=f'Install Mermaid globally with npm, as in <a href="{MERMAID_DOCS}">its '
            "installation guide</a>, or for Markdown Viewer only with the command below. "
            "Then reload the document.",
            body_use_markup=True,
            extra_child=command,
            prefer_wide_layout=True,
        )
        dialog.add_response("close", "_Close")
        dialog.add_response("copy", "C_opy Command")
        dialog.set_default_response("copy")
        dialog.set_response_appearance("copy", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response::copy", lambda *_: self.get_clipboard().set(MERMAID_INSTALL))
        dialog.present(self)

    def on_file_changed(self, _monitor, _file, _other, event):
        if event in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.CREATED):
            if not self.reload_pending:  # debounce bursts of events
                self.reload_pending = True
                GLib.timeout_add(150, self.reload_keep_scroll)

    def reload_keep_scroll(self):
        self.reload_pending = False
        if self.has_document():
            self.web.evaluate_javascript(
                "window.scrollY", -1, None, None, None, self.on_scroll_read
            )
        return GLib.SOURCE_REMOVE

    def on_scroll_read(self, web, result):
        try:
            y = web.evaluate_javascript_finish(result).to_double()
        except GLib.Error:
            y = 0
        self.render(y)

    # --- keyboard ----------------------------------------------------------
    def on_key_pressed(self, _controller, keyval, _keycode, state):
        """j / k / g / G scroll the page, unless they're being typed somewhere."""
        script = SCROLL_KEYS.get(keyval)
        if (
            script is None
            or state & SCROLL_KEY_BLOCKERS
            or self.stack.get_visible_child_name() != "doc"
            or self.get_visible_dialog()
            or isinstance(self.get_focus(), Gtk.Editable)
        ):
            return False
        self.web.evaluate_javascript(script, -1, None, None, None, None, None)
        return True

    # --- links -------------------------------------------------------------
    def on_decide_policy(self, _web, decision, dtype):
        """Deny by default: the view only ever shows what render() loads.
        Link clicks are handled here instead of navigating the view."""
        policy = WebKit.PolicyDecisionType
        if dtype not in (policy.NAVIGATION_ACTION, policy.NEW_WINDOW_ACTION):
            return False  # responses to navigations already allowed
        action = decision.get_navigation_action()
        link_clicked = action.get_navigation_type() == WebKit.NavigationType.LINK_CLICKED
        uri = action.get_request().get_uri()
        target = uri.split("#", 1)[0]

        if dtype == policy.NAVIGATION_ACTION:
            if self.expect_load and not link_clicked:  # our own load_html()
                self.expect_load = False
                return False
            if self.has_document() and target == self.page_uri() and "#" in uri:
                return False  # in-page anchor
        decision.ignore()  # meta refresh, forms, iframes, new windows, ...
        if link_clicked:
            self.open_link(uri, target)
        return True

    def open_link(self, uri, target):
        scheme = (GLib.Uri.peek_scheme(uri) or "").lower()
        if scheme == "file":
            gfile = Gio.File.new_for_uri(target)
            if target.endswith(MD_SUFFIXES):
                self.load(gfile)  # follow links to other notes
            else:
                # Show other local files rather than run their default app.
                Gtk.FileLauncher.new(gfile).open_containing_folder(self, None, None)
        elif scheme in EXTERNAL_SCHEMES:
            Gtk.UriLauncher.new(uri).launch(self, None, None)
        # Anything else (custom app schemes, ftp:, ...) is ignored.
