import os
import sys

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango, WebKit

from .markdown import count_words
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

# Vim-style keys. Scrolling: key to the script that scrolls the page.
SCROLL_KEYS = {
    Gdk.KEY_j: "scrollBy(0, 60)",
    Gdk.KEY_k: "scrollBy(0, -60)",
    Gdk.KEY_g: "scrollTo(0, 0)",
    Gdk.KEY_G: "scrollTo(0, document.documentElement.scrollHeight)",
}
# Find: / opens the find bar, n and N go to the next and previous match.
FIND_KEYS = (Gdk.KEY_slash, Gdk.KEY_n, Gdk.KEY_N)
# Shift is left out: it is part of G and N, and of / on some layouts.
VIM_KEY_BLOCKERS = (
    Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK
)

# Find in page: any case, wrapping around past either end of the page.
FIND_OPTIONS = WebKit.FindOptions.CASE_INSENSITIVE | WebKit.FindOptions.WRAP_AROUND
MAX_MATCHES = 1000  # matches counted; more show as "1000+"
# Highlights every match, in its own script world, apart from the page; ""
# clears them. WebKit's find overlay barely shows on dark pages, so the
# matches go in the "find-match" custom highlight and the "finding" class on
# <html> recolors the selection, which is the current match (see BASE_CSS).
# window.find() collects the matches, so they are the ones WebKit's own find
# selects and counts; the selection and the scroll position are put back.
FIND_WORLD = "mdview-find"
FIND_HIGHLIGHT_JS = """
const root = document.documentElement;
root.classList.toggle("finding", text !== "");
CSS.highlights.delete("find-match");
if (text === "") return;
const selection = getSelection();
const current = selection.rangeCount ? selection.getRangeAt(0) : null;
const x = scrollX, y = scrollY;
const matches = [];
selection.removeAllRanges();
// Case-insensitive, forwards, no wrap-around: it stops after the last match.
while (matches.length < max && find(text, false, false, false, false, false, false))
  matches.push(selection.getRangeAt(0));
selection.removeAllRanges();
if (current) selection.addRange(current);
scrollTo(x, y);
CSS.highlights.set("find-match", new Highlight(...matches));
"""

# Scroll progress for the status bar. The script runs in its own world, apart
# from the page (whose scripts never run), and posts the percentage scrolled to
# the "scroll" message handler whenever it changes.
STATUS_WORLD = "mdview-status"
SCROLL_PROGRESS_JS = """
(() => {
  let last = null, queued = false;
  const post = () => {
    queued = false;
    const range = document.documentElement.scrollHeight - innerHeight;
    const percent = range > 0 ? Math.min(100, Math.max(0, Math.round(100 * scrollY / range))) : 100;
    if (percent !== last) {
      last = percent;
      webkit.messageHandlers.scroll.postMessage(percent);
    }
  };
  const queue = () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(post);
    }
  };
  addEventListener("scroll", queue, {passive: true});
  addEventListener("resize", queue);
  new ResizeObserver(queue).observe(document.body);  // images, Mermaid diagrams
  queue();
})();
"""

# Scrolls to a line of the source (from 0), for `mdview --line`. Block elements
# carry the line they start on as data-line (see source_lines()). The page goes
# to the last block starting at or before the line, or, for a line inside a
# block (a long code block or paragraph), to the point as far between that
# block and the next as the line is between their first lines. Footnotes are
# moved to the end of the page, so a following block may be above it.
GOTO_LINE_JS = """
let before = null, after = null, first = -1, next = Infinity;
for (const el of document.querySelectorAll("[data-line]")) {
  const n = Number(el.dataset.line);
  if (n <= line && n >= first) {  // the innermost of blocks on the same line
    before = el;
    first = n;
  } else if (n > line && n < next) {
    after = el;
    next = n;
  }
}
if (!before) return scrollTo(0, 0);
const top = (el) => el.getBoundingClientRect().top + scrollY;
let y = top(before);
if (after && line > first && top(after) > y)
  y += (top(after) - y) * (line - first) / (next - first);
scrollTo(0, Math.max(0, y - margin));
"""
GOTO_LINE_MARGIN = 16  # pixels of the page kept above the line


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
        self.find_from_slash = False  # opened with /: Enter goes back to the page
        self.stats = ""  # "N lines · N words" of the rendered document
        self.progress = None  # percentage scrolled, from SCROLL_PROGRESS_JS
        self.loaded_as = None  # "Loaded" / "Reloaded": stamped by the next render()
        self.window_name = None  # NAME of `mdview --window NAME`, for editor previews
        self.page_ready = False  # the page is loaded and its diagrams drawn
        self.goto_line = None  # line (from 0) to scroll to once the page is ready

        for name, callback, ptype in (
            ("open", lambda *_: self.choose_file(), None),
            ("open-recent", self.on_open_recent, GLib.VariantType("s")),
            ("show-recent", lambda *_: self.open_btn.popup(), None),
            ("reload", lambda *_: self.reload_document(), None),
            ("find", lambda *_: self.show_find(), None),
            ("find-next", lambda *_: self.find_step(True), None),
            ("find-previous", lambda *_: self.find_step(False), None),
        ):
            action = Gio.SimpleAction.new(name, ptype)
            action.connect("activate", callback)
            self.add_action(action)
        self.lookup_action("reload").set_enabled(False)
        for name in ("find", "find-next", "find-previous"):
            self.lookup_action(name).set_enabled(False)

        header = Adw.HeaderBar()

        # Left: "Open" split button; its dropdown lists recent documents.
        self.open_btn = Adw.SplitButton(
            label="_Open",
            use_underline=True,
            action_name="win.open",
            menu_model=app.recent_menu,
            tooltip_text="Open a File (Ctrl+O)",
            dropdown_tooltip="Recent Files (Shift+Ctrl+O)",
        )
        header.pack_start(self.open_btn)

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

        # Its active state follows the find bar's, set up below.
        self.find_btn = Gtk.ToggleButton(
            icon_name="edit-find-symbolic", tooltip_text="Find (Ctrl+F)", sensitive=False
        )
        header.pack_end(self.find_btn)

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

        scripts = self.web.get_user_content_manager()
        scripts.register_script_message_handler("scroll", STATUS_WORLD)
        scripts.connect("script-message-received::scroll", self.on_scroll_message)
        self.progress_script = WebKit.UserScript.new_for_world(
            SCROLL_PROGRESS_JS,
            WebKit.UserContentInjectedFrames.TOP_FRAME,
            WebKit.UserScriptInjectionTime.END,
            STATUS_WORLD,
            None,
            None,
        )
        self.finder = self.web.get_find_controller()
        self.finder.connect("counted-matches", self.on_counted_matches)

        self.find_bar = self.build_find_bar()
        self.find_bar.bind_property(
            "search-mode-enabled",
            self.find_btn,
            "active",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE,
        )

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
        view.add_top_bar(self.find_bar)
        view.add_top_bar(self.mermaid_banner)
        view.set_content(self.stack)
        view.add_bottom_bar(self.build_status_bar())
        view.set_reveal_bottom_bars(False)  # until there's a document
        self.view = view
        self.set_content(view)
        self.update_web_background()

        # Capture phase, so the keys work wherever the focus is in the window,
        # not only once the page has been clicked.
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key_pressed)
        self.add_controller(keys)
        # Escape in the page closes the find bar. Not on the window: keys
        # typed in its popovers (the main menu) pass through the window too.
        page_keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        page_keys.connect("key-pressed", self.on_page_key_pressed)
        self.web.add_controller(page_keys)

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
        width.append("Keep _Line Breaks", "app.line-breaks")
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

    def build_status_bar(self):
        """Document stats and scroll progress on the left, the time the
        document was last (re)loaded on the right."""
        self.status_info = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.status_time = Gtk.Label(xalign=1)
        bar = Gtk.Box(spacing=12, css_classes=["status-bar"])
        for label in (self.status_info, self.status_time):
            label.add_css_class("caption")
            label.add_css_class("numeric")
            label.add_css_class("dim-label")
            bar.append(label)
        return bar

    def build_find_bar(self):
        self.find_entry = Gtk.SearchEntry(placeholder_text="Find in Document", width_chars=30)
        self.find_entry.connect("search-changed", lambda *_: self.find())
        self.find_entry.connect("activate", lambda *_: self.on_find_activate())
        self.find_entry.connect("next-match", lambda *_: self.find_step(True))
        self.find_entry.connect("previous-match", lambda *_: self.find_step(False))
        # Capture phase: the entry's text field would take Enter first.
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_find_key_pressed)
        self.find_entry.add_controller(keys)

        nav = Gtk.Box(css_classes=["linked"])
        for icon, tooltip, action in (
            ("go-up-symbolic", "Previous Match (Shift+Ctrl+G)", "win.find-previous"),
            ("go-down-symbolic", "Next Match (Ctrl+G)", "win.find-next"),
        ):
            nav.append(Gtk.Button(icon_name=icon, tooltip_text=tooltip, action_name=action))

        # Wide enough for "1000+ matches", so the bar doesn't shift as it changes.
        self.find_count = Gtk.Label(xalign=0, width_chars=13, css_classes=["dim-label", "numeric"])

        box = Gtk.Box(spacing=6)
        box.append(self.find_entry)
        box.append(nav)
        box.append(self.find_count)
        bar = Gtk.SearchBar(child=box, show_close_button=True)
        bar.connect_entry(self.find_entry)  # Escape in the entry closes the bar
        bar.connect("notify::search-mode-enabled", self.on_find_bar_toggled)
        return bar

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
        self.page_ready = False
        self.goto_line = None
        if self.monitor:
            self.monitor.cancel()
            self.monitor = None
        has_document = self.has_document()
        self.lookup_action("find").set_enabled(has_document)
        self.find_btn.set_sensitive(has_document)
        if not has_document:
            self.find_bar.set_search_mode(False)
        self.view.set_reveal_bottom_bars(has_document)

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
        self.loaded_as = "Loaded"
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
        self.loaded_as = "Loaded"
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
        if self.loaded_as:  # not for restyles, which read the same file again
            now = GLib.DateTime.new_now_local().format("%X")
            self.status_time.set_label(f"{self.loaded_as} {now}")
            self.loaded_as = None
        lines = len(text.splitlines())
        words = count_words(tokens)
        self.stats = f"{lines:,} {'line' if lines == 1 else 'lines'} · "
        self.stats += f"{words:,} {'word' if words == 1 else 'words'}"
        self.progress = None  # until the new page reports it
        self.update_status()
        body = self.md.renderer.render(tokens, self.md.options, {})
        app = self.get_application()
        css = page_css(app.palette, app.font_family, app.font_size, app.page_width == "wide")
        diagrams = has_mermaid(tokens)
        self.mermaid = app.mermaid_script() if diagrams else None
        self.mermaid_banner.set_revealed(diagrams and not self.mermaid)
        # The library loads with the page, and only on pages with diagrams.
        scripts = self.web.get_user_content_manager()
        scripts.remove_all_scripts()
        scripts.add_script(self.progress_script)
        if self.mermaid:
            scripts.add_script(self.mermaid)
            css += MERMAID_PENDING_CSS
        html = (
            f"<!doctype html><html><head><meta charset='utf-8'>"
            f'<meta http-equiv="Content-Security-Policy" content="{PAGE_CSP}">'
            f"<style>{css}</style></head><body>{body}</body></html>"
        )
        self.scroll_to = scroll_y
        self.page_ready = False
        self.expect_load = True
        self.load_serial += 1
        self.web.load_html(html, self.page_uri())

    def on_load_changed(self, web, event):
        if event != WebKit.LoadEvent.FINISHED:
            return
        if self.find_bar.get_search_mode():
            self.count_matches()  # the highlights went with the old page
            self.mark_finding()
        if self.goto_line is not None:
            self.scroll_to = 0  # page_drawn() scrolls to the line instead
        if self.mermaid:
            self.run_mermaid()
        else:
            if self.scroll_to:
                script = f"scrollTo(0, {int(self.scroll_to)})"
                web.evaluate_javascript(script, -1, None, None, None, None, None)
            self.page_drawn()
        self.scroll_to = 0

    def page_drawn(self):
        """The page has loaded, with its diagrams: its layout is final."""
        self.page_ready = True
        if self.goto_line is not None:
            self.scroll_to_line()

    # --- going to a line ---------------------------------------------------
    def show_line(self, line):
        """Scroll to a line of the document, counted from 1 (`--line`), now
        or, while a page is loading, once it's ready."""
        self.goto_line = max(line, 1) - 1
        if self.page_ready:
            self.scroll_to_line()

    def scroll_to_line(self):
        args = GLib.Variant(
            "a{sv}",
            {
                "line": GLib.Variant.new_int32(self.goto_line),
                "margin": GLib.Variant.new_int32(GOTO_LINE_MARGIN),
            },
        )
        self.goto_line = None
        self.web.call_async_javascript_function(
            GOTO_LINE_JS, -1, args, None, None, None, self.on_scrolled_to_line
        )

    def on_scrolled_to_line(self, web, result):
        try:
            web.call_async_javascript_function_finish(result)
        except GLib.Error as e:
            print(f"mdview: going to the line failed: {e.message}", file=sys.stderr)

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
        if serial == self.load_serial:
            self.page_drawn()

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
                GLib.timeout_add(150, self.reload_document)

    def reload_document(self):
        """Read the document again (Ctrl+R, or the file changed on disk)."""
        if self.file:
            self.loaded_as = "Reloaded"
        return self.reload_keep_scroll()

    def reload_keep_scroll(self):
        self.reload_pending = False
        if self.has_document():
            self.page_ready = False  # a --line now waits for the new page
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

    # --- status bar --------------------------------------------------------
    def on_scroll_message(self, _scripts, value):
        self.progress = value.to_int32()
        self.update_status()

    def update_status(self):
        info = self.stats
        if self.progress is not None:
            info += f" · {self.progress}%"
        self.status_info.set_label(info)

    # --- find ----------------------------------------------------------------
    def show_find(self, from_slash=False):
        """Ctrl+F or /: open the find bar, or go back to it, with its text
        selected."""
        self.find_from_slash = from_slash
        self.find_bar.set_search_mode(True)
        self.find_entry.grab_focus()
        self.find_entry.select_region(0, -1)

    def on_find_bar_toggled(self, bar, _pspec):
        """Closing the bar clears the entry (GtkSearchBar does that) and the
        highlights, and gives the focus back to the page."""
        self.update_find_actions()
        if not bar.get_search_mode():
            self.find_from_slash = False
            self.finder.search_finish()
            self.mark_finding()
            if self.stack.get_visible_child_name() == "doc":
                self.web.grab_focus()

    def find(self):
        """Highlight the entry's text in the page, select its first match and
        count them all."""
        text = self.find_entry.get_text()
        if text:
            self.finder.search(text, FIND_OPTIONS, MAX_MATCHES)
            self.count_matches()
        else:
            self.finder.search_finish()
            self.show_match_count(None)
        self.mark_finding()
        self.update_find_actions()

    def mark_finding(self):
        """Highlight every match of the entry's text while the bar is open,
        or clear the highlights."""
        text = self.find_entry.get_text() if self.find_bar.get_search_mode() else ""
        args = GLib.Variant(
            "a{sv}",
            {"text": GLib.Variant.new_string(text), "max": GLib.Variant.new_int32(MAX_MATCHES)},
        )
        self.web.call_async_javascript_function(
            FIND_HIGHLIGHT_JS, -1, args, FIND_WORLD, None, None, self.on_marked
        )

    def on_marked(self, web, result):
        try:
            web.call_async_javascript_function_finish(result)
        except GLib.Error as e:
            print(f"mdview: highlighting the matches failed: {e.message}", file=sys.stderr)

    def on_find_activate(self):
        """Enter: the next match. After /, as in Vim, it ends the typing
        instead: the focus goes back to the page, where n and N step."""
        if not self.find_from_slash:
            self.find_step(True)
            return
        text = self.find_entry.get_text()
        if text and self.finder.get_search_text() != text:
            self.find()
        self.web.grab_focus()

    def find_step(self, forward):
        text = self.find_entry.get_text()
        if not text:
            return
        if self.finder.get_search_text() != text:
            self.find()  # typed text the delayed search-changed hasn't searched yet
        elif forward:
            self.finder.search_next()
        else:
            self.finder.search_previous()

    def count_matches(self):
        text = self.find_entry.get_text()
        if text:
            self.finder.count_matches(text, FIND_OPTIONS, MAX_MATCHES)

    def on_counted_matches(self, _finder, count):
        if self.find_bar.get_search_mode() and self.find_entry.get_text():
            self.show_match_count(count)

    def show_match_count(self, count):
        """count: the number of matches, or None for no search."""
        if count is None:
            label = ""
        elif count == 0:
            label = "No matches"
        elif count == 1:
            label = "1 match"
        elif count >= MAX_MATCHES:
            label = f"{MAX_MATCHES}+ matches"
        else:
            label = f"{count} matches"
        self.find_count.set_label(label)
        if count == 0:
            self.find_entry.add_css_class("error")
        else:
            self.find_entry.remove_css_class("error")

    def update_find_actions(self):
        active = self.find_bar.get_search_mode() and bool(self.find_entry.get_text())
        self.lookup_action("find-next").set_enabled(active)
        self.lookup_action("find-previous").set_enabled(active)

    def on_find_key_pressed(self, _controller, keyval, _keycode, state):
        """Shift+Enter in the entry goes to the previous match."""
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & Gdk.ModifierType.SHIFT_MASK:
            self.find_step(False)
            return True
        return False

    def on_page_key_pressed(self, _controller, keyval, _keycode, _state):
        if keyval == Gdk.KEY_Escape and self.find_bar.get_search_mode():
            self.find_bar.set_search_mode(False)
            return True
        return False

    # --- keyboard ----------------------------------------------------------
    def on_key_pressed(self, _controller, keyval, _keycode, state):
        """Vim-style keys, unless they're being typed somewhere: j / k / g / G
        scroll the page, / opens the find bar, n / N go to the next / previous
        match while it has text."""
        script = SCROLL_KEYS.get(keyval)
        if (
            (script is None and keyval not in FIND_KEYS)
            or state & VIM_KEY_BLOCKERS
            or self.stack.get_visible_child_name() != "doc"
            or self.get_visible_dialog()
            or isinstance(self.get_focus(), Gtk.Editable)
        ):
            return False
        if keyval == Gdk.KEY_slash:
            if not self.lookup_action("find").get_enabled():
                return False
            self.show_find(from_slash=True)
            return True
        if keyval in (Gdk.KEY_n, Gdk.KEY_N):
            if not self.lookup_action("find-next").get_enabled():
                return False
            self.find_step(keyval == Gdk.KEY_n)
            return True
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
