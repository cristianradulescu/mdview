#!/usr/bin/env python3
"""Minimal Markdown viewer for GNOME: GTK4 + libadwaita + WebKitGTK."""

__version__ = "0.1.0"

import html
import os
import re
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, WebKit  # noqa: E402
from linkify_it import LinkifyIt  # noqa: E402
from markdown_it import MarkdownIt  # noqa: E402
from markdown_it.token import Token as MdToken  # noqa: E402
from mdit_py_plugins.anchors import anchors_plugin  # noqa: E402
from mdit_py_plugins.footnote import footnote_plugin  # noqa: E402
from mdit_py_plugins.tasklists import tasklists_plugin  # noqa: E402
from pygments import highlight as pyg_highlight  # noqa: E402
from pygments.formatters import HtmlFormatter  # noqa: E402
from pygments.lexers import get_lexer_by_name  # noqa: E402
from pygments.style import Style  # noqa: E402
from pygments.styles import get_style_by_name  # noqa: E402
from pygments.token import (  # noqa: E402
    Comment,
    Error,
    Generic,
    Keyword,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Token,
)
from pygments.util import ClassNotFound  # noqa: E402

APP_ID = "io.github.cristianradulescu.MdView"
PROJECT_URL = "https://github.com/cristianradulescu/mdview"
MD_PATTERNS = ("*.md", "*.markdown", "*.mdown", "*.mkd")
MD_SUFFIXES = tuple(p[1:] for p in MD_PATTERNS)
MAX_RECENT = 10

# Link schemes handed to the desktop (browser, mail client).
EXTERNAL_SCHEMES = ("http", "https", "mailto")
# Extra layer on top of the policy handler: no plugins, forms or <base>.
PAGE_CSP = "object-src 'none'; form-action 'none'; base-uri 'none'"

# Mermaid isn't bundled: the user installs it with npm if they want diagrams.
# Found in a global npm install, or in one just for mdview (MERMAID_INSTALL).
MERMAID_DOCS = "https://mermaid.js.org/intro/getting-started.html#_5-adding-mermaid-as-a-dependency"
MERMAID_INSTALL = "npm install --prefix ~/.local/share/mdview mermaid"
MERMAID_PATHS = [
    os.path.join(GLib.get_user_data_dir(), "mdview", "node_modules"),
    "/usr/local/lib/node_modules",
    "/usr/lib/node_modules",
]
MERMAID_JS = os.path.join("mermaid", "dist", "mermaid.min.js")
# Script world the library runs in, apart from the page. A world only keeps its
# globals while a UserScript holds it, so the library is injected as one.
MERMAID_WORLD = "mdview"
# Runs in MERMAID_WORLD once the page (and with it the library) has loaded.
# Each diagram's source is replaced by its SVG; a broken one stays as source
# with the parser's message under it. Then the saved scroll position is restored.
MERMAID_RUN = """
mermaid.initialize({startOnLoad: false, securityLevel: "strict", theme,
                    suppressErrorRendering: true});
const blocks = document.querySelectorAll("pre.mermaid");
for (const [i, pre] of blocks.entries()) {
  try {
    const {svg} = await mermaid.render(`mdview-mermaid-${i}`, pre.textContent);
    const div = document.createElement("div");
    div.className = "mermaid";
    div.innerHTML = svg;
    pre.replaceWith(div);
  } catch (e) {
    const note = document.createElement("p");
    note.className = "mermaid-error";
    note.textContent = `Mermaid: ${e?.message ?? e}`;
    pre.classList.add("failed");
    pre.after(note);
  }
}
if (y) scrollTo(0, y);
"""
# Added to the page while diagrams are pending, so their source doesn't flash.
MERMAID_PENDING_CSS = "pre.mermaid:not(.failed) { visibility: hidden; }"
MERMAID_SHOW_SOURCE = (
    'for (const p of document.querySelectorAll("pre.mermaid")) p.classList.add("failed")'
)


# Catppuccin (https://catppuccin.com/palette, MIT). Pygments doesn't ship it,
# so the styles are built here from the palette, following Catppuccin's style
# guide: keywords mauve, strings green, numbers and constants peach, etc.
CATPPUCCIN = {
    "latte": {
        "base": "#eff1f5",
        "text": "#4c4f69",
        "overlay2": "#7c7f93",
        "overlay0": "#9ca0b0",
        "surface1": "#bcc0cc",
        "pink": "#ea76cb",
        "mauve": "#8839ef",
        "red": "#d20f39",
        "maroon": "#e64553",
        "peach": "#fe640b",
        "yellow": "#df8e1d",
        "green": "#40a02b",
        "teal": "#179299",
        "sky": "#04a5e5",
        "blue": "#1e66f5",
    },
    "mocha": {
        "base": "#1e1e2e",
        "text": "#cdd6f4",
        "overlay2": "#9399b2",
        "overlay0": "#6c7086",
        "surface1": "#45475a",
        "pink": "#f5c2e7",
        "mauve": "#cba6f7",
        "red": "#f38ba8",
        "maroon": "#eba0ac",
        "peach": "#fab387",
        "yellow": "#f9e2af",
        "green": "#a6e3a1",
        "teal": "#94e2d5",
        "sky": "#89dceb",
        "blue": "#89b4fa",
    },
}


def catppuccin_style(flavor):
    c = CATPPUCCIN[flavor]
    return type(
        f"Catppuccin{flavor.title()}Style",
        (Style,),
        {
            "background_color": c["base"],
            "highlight_color": c["surface1"],
            "styles": {
                Token: c["text"],
                Comment: f"italic {c['overlay2']}",
                Comment.Preproc: c["pink"],
                Keyword: c["mauve"],
                Keyword.Constant: c["peach"],
                Keyword.Type: c["yellow"],
                Name.Attribute: c["blue"],
                Name.Builtin: c["red"],
                Name.Builtin.Pseudo: c["red"],
                Name.Class: c["yellow"],
                Name.Constant: c["peach"],
                Name.Decorator: c["peach"],
                Name.Exception: c["yellow"],
                Name.Function: c["blue"],
                Name.Label: c["teal"],
                Name.Namespace: c["yellow"],
                Name.Tag: c["mauve"],
                Name.Variable: c["maroon"],
                Number: c["peach"],
                Operator: c["sky"],
                Operator.Word: c["mauve"],
                Punctuation: c["overlay2"],
                String: c["green"],
                String.Escape: c["pink"],
                String.Regex: c["pink"],
                String.Interpol: c["pink"],
                Generic.Deleted: c["red"],
                Generic.Inserted: c["green"],
                Generic.Heading: f"bold {c['blue']}",
                Generic.Subheading: f"bold {c['teal']}",
                Generic.Emph: "italic",
                Generic.Strong: "bold",
                Generic.Prompt: c["overlay0"],
                Generic.Output: c["overlay0"],
                Error: c["red"],
            },
        },
    )


# Color schemes, like GNOME Text Editor's: each one has a light and a dark
# variant (Pygments style names or Style classes), picked by the current
# light/dark style. "Adwaita" keeps the page in libadwaita colors and only
# styles code blocks.
SCHEMES = {
    "adwaita": ("Adwaita", "default", "native"),
    "catppuccin": ("Catppuccin", catppuccin_style("latte"), catppuccin_style("mocha")),
    "solarized": ("Solarized", "solarized-light", "solarized-dark"),
    "gruvbox": ("Gruvbox", "gruvbox-light", "gruvbox-dark"),
    "paraiso": ("Paraíso", "paraiso-light", "paraiso-dark"),
    "stata": ("Stata", "stata-light", "stata-dark"),
}
ADWAITA_PAGE = {False: ("#ffffff", "rgba(0,0,0,.8)"), True: ("#1e1e1e", "#ffffff")}
LINK_COLOR = {False: "#1c71d8", True: "#78aeed"}

# GitHub alerts: "> [!NOTE]" and friends. Title, light color, dark color.
ALERTS = {
    "note": ("Note", "#0969da", "#4493f8"),
    "tip": ("Tip", "#1a7f37", "#3fb950"),
    "important": ("Important", "#8250df", "#ab7df8"),
    "warning": ("Warning", "#9a6700", "#d29922"),
    "caution": ("Caution", "#d1242f", "#f85149"),
}
ALERT_RE = re.compile(rf"\[!({'|'.join(ALERTS)})\][ \t]*(?:\n|$)", re.IGNORECASE)

# Document font: a chosen family goes in front of this fallback stack.
DEFAULT_FONTS = 'Ubuntu, Cantarell, "Noto Sans", sans-serif'
DEFAULT_FONT_SIZE = 16.0  # points
MIN_FONT_SIZE, MAX_FONT_SIZE = 8.0, 48.0

BASE_CSS = """
:root { color-scheme: %(scheme)s; }
html { background: %(bg)s; color: %(fg)s; }
body { max-width: 52rem; margin: 2rem auto; padding: 0 1.5rem;
       font-family: %(font)s; font-size: %(size)gpt; line-height: 1.8;
       overflow-wrap: break-word; }
pre, code { font-family: "JetBrainsMonoNL Nerd Font", "DejaVu Sans Mono", monospace; }
code { background: rgba(127,127,127,.15); padding: .1em .3em; border-radius: 4px; }
pre, pre.hl { background: rgba(127,127,127,.12); padding: 1em; border-radius: 6px;
              overflow-x: auto; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; }
th, td { border: 1px solid rgba(127,127,127,.4); padding: .4em .8em; }
blockquote { margin-left: 0; padding-left: 1em; border-left: 4px solid rgba(127,127,127,.4);
             opacity: .85; }
blockquote.alert { opacity: 1; }
.alert-title { margin-bottom: 0; font-weight: bold; }
.alert-title + p { margin-top: 0; }
li.task-list-item { list-style: none; }
.task-list-item-checkbox { margin: 0 .5em 0 -1.5em; vertical-align: middle; }
sup { line-height: 0; }
.footnote-ref a, .footnote-backref { text-decoration: none; }
.footnotes { font-size: .9em; }
.footnotes-sep { border: none; border-top: 1px solid rgba(127,127,127,.4); }
img { max-width: 100%%; }
a { color: %(link)s; }
div.mermaid { margin: 1em 0; text-align: center; overflow-x: auto; }
.mermaid-error { margin-top: -.5em; font-family: monospace; font-size: .8em; line-height: 1.4;
                 color: #e01b24; white-space: pre-wrap; }
"""

# GTK styling for the light/dark/follow circles, adapted from GNOME Text Editor,
# and for the command in the Mermaid install dialog.
APP_CSS = """
.command { padding: 9px 12px; }
.theme-selector { margin: 9px; }
.theme-selector checkbutton {
  padding: 1px; min-width: 44px; min-height: 44px;
  background-clip: content-box; border-radius: 9999px;
  box-shadow: inset 0 0 0 1px alpha(currentColor, .15);
}
.theme-selector checkbutton:checked { box-shadow: inset 0 0 0 2px @accent_bg_color; }
.theme-selector checkbutton.follow {
  background-image: linear-gradient(to bottom right, #fff 49.99%, #202020 50.01%);
}
.theme-selector checkbutton.light { background-color: #fff; }
.theme-selector checkbutton.dark { background-color: #202020; }
.theme-selector checkbutton radio {
  -gtk-icon-source: none; border: none; box-shadow: none; background: none;
  min-width: 12px; min-height: 12px; padding: 2px;
  transform: translate(27px, 14px);
}
.theme-selector checkbutton radio:checked {
  -gtk-icon-source: -gtk-icontheme("object-select-symbolic");
  background-color: @accent_bg_color; color: @accent_fg_color;
}
"""

_FORMATTER = HtmlFormatter(nowrap=True)


def highlight_code(code, lang, _attrs):
    """Called by markdown-it for every fenced block. Returning "" falls back
    to the plain <pre><code> rendering (e.g. no language or unknown one)."""
    if lang == "mermaid":  # source until (and unless) Mermaid draws it
        return f'<pre class="mermaid">{html.escape(code)}</pre>'
    if not lang:
        return ""
    try:
        lexer = get_lexer_by_name(lang)
    except ClassNotFound:
        return ""
    # Output starts with "<pre", so markdown-it uses it verbatim.
    return f'<pre class="hl"><code>{pyg_highlight(code, lexer, _FORMATTER)}</code></pre>'


class GithubLinkify(LinkifyIt):
    """Links bare URLs the way GitHub does: with a scheme, starting with
    "www.", or e-mail addresses. Other bare names stay text: "README.md" and
    "setup.py" would otherwise become links (.md and .py are domains)."""

    def match(self, text):
        return [
            m for m in super().match(text) or [] if m.schema or m.raw.lower().startswith("www.")
        ]


def github_alerts(state):
    """Core rule, run before inline parsing: a top-level blockquote whose
    first line is "[!NOTE]" (or TIP, IMPORTANT, WARNING, CAUTION) becomes an
    alert, with the marker replaced by a title."""
    tokens = state.tokens
    for i in reversed(range(len(tokens) - 2)):  # backwards: edits shift what follows
        tok = tokens[i]
        if tok.type != "blockquote_open" or tok.level or tokens[i + 1].type != "paragraph_open":
            continue
        inline = tokens[i + 2]
        m = ALERT_RE.match(inline.content)
        if not m:
            continue
        kind = m.group(1).lower()
        tok.attrSet("class", f"alert alert-{kind}")
        title = MdToken("html_block", "", 0, level=1, block=True)
        title.content = f'<p class="alert-title">{ALERTS[kind][0]}</p>\n'
        inline.content = inline.content[m.end() :]
        if inline.content:
            tokens.insert(i + 1, title)
        else:  # the marker was the whole paragraph
            tokens[i + 1 : i + 4] = [title]


def make_markdown():
    """CommonMark plus what GitHub adds: tables, strikethrough, task lists,
    footnotes, alerts, autolinked URLs and heading ids for #anchor links."""
    md = (
        MarkdownIt("commonmark", {"highlight": highlight_code, "linkify": True})
        .enable(["table", "strikethrough", "linkify"])
        .use(tasklists_plugin)
        .use(footnote_plugin)
        .use(anchors_plugin, max_level=6)
    )
    md.linkify = GithubLinkify()
    md.core.ruler.after("block", "github_alerts", github_alerts)
    # "[1]" every time, as on GitHub: the plugin numbers repeats "[1:1]".
    md.add_render_rule(
        "footnote_caption",
        lambda _self, tokens, idx, _opts, _env: f"[{tokens[idx].meta['id'] + 1}]",
    )
    return md


def scheme_style(scheme, dark):
    """The Pygments Style class for a scheme's light or dark variant."""
    style = SCHEMES[scheme][2 if dark else 1]
    return get_style_by_name(style) if isinstance(style, str) else style


def page_colors(scheme, dark):
    """(background, foreground) for the document page."""
    if scheme == "adwaita":
        return ADWAITA_PAGE[dark]
    style = scheme_style(scheme, dark)
    fg = style.style_for_token(Token.Text)["color"]
    return style.background_color, f"#{fg}" if fg else ADWAITA_PAGE[dark][1]


def css_font_stack(family):
    if not family:
        return DEFAULT_FONTS
    quoted = family.replace("\\", "\\\\").replace('"', '\\"').replace("<", "\\3c ")
    return f'"{quoted}", {DEFAULT_FONTS}'


def page_css(scheme, dark, font_family, font_size):
    bg, fg = page_colors(scheme, dark)
    css = BASE_CSS % {
        "scheme": "dark" if dark else "light",
        "bg": bg,
        "fg": fg,
        "link": LINK_COLOR[dark],
        "font": css_font_stack(font_family),
        "size": font_size,
    }
    for kind, (_title, light, dark_color) in ALERTS.items():
        color = dark_color if dark else light
        css += (
            f"blockquote.alert-{kind} {{ border-left-color: {color}; }}"
            f".alert-{kind} .alert-title {{ color: {color}; }}"
        )
    style = scheme_style(scheme, dark)
    # Pygments' own block background is dropped (the rule above wins on
    # specificity), so code blocks are a subtle tint of the page instead.
    return (
        css
        + HtmlFormatter(style=style).get_style_defs(".hl")
        + "pre.hl { background: rgba(127,127,127,.12); }"
    )


def has_mermaid(tokens):
    return any(t.type == "fence" and t.info.split()[:1] == ["mermaid"] for t in tokens)


def menu_label(text):
    """Menu labels treat "_" as a mnemonic marker; keep it literal."""
    return text.replace("_", "__")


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


class ThemeSelector(Gtk.Box):
    """Follow / Light / Dark circles shown at the top of the main menu."""

    def __init__(self):
        super().__init__(halign=Gtk.Align.CENTER, spacing=18, css_classes=["theme-selector"])
        style_manager = Adw.StyleManager.get_default()
        group = None
        for value, tooltip in (
            ("follow", "Follow System Style"),
            ("light", "Light Style"),
            ("dark", "Dark Style"),
        ):
            btn = Gtk.CheckButton(
                css_classes=[value],
                tooltip_text=tooltip,
                halign=Gtk.Align.CENTER,
                focus_on_click=False,
                action_name="app.color-scheme",
                action_target=GLib.Variant.new_string(value),
            )
            btn.set_group(group)
            group = group or btn
            if value == "follow":
                style_manager.bind_property(
                    "system-supports-color-schemes",
                    btn,
                    "visible",
                    GObject.BindingFlags.SYNC_CREATE,
                )
            self.append(btn)


class FontSizeRow(Gtk.Box):
    """ "−  16 pt  +" row in the main menu, like GNOME Text Editor's zoom row.
    The middle button resets to the default size."""

    def __init__(self, app):
        super().__init__(halign=Gtk.Align.CENTER, spacing=12, margin_top=3, margin_bottom=3)
        smaller = Gtk.Button(
            icon_name="zoom-out-symbolic",
            tooltip_text="Smaller Text (Ctrl+−)",
            action_name="app.font-size-decrease",
            css_classes=["flat", "circular"],
        )
        reset = Gtk.Button(
            tooltip_text="Reset Text Size (Ctrl+0)",
            action_name="app.font-size-reset",
            css_classes=["flat"],
            width_request=80,
        )
        larger = Gtk.Button(
            icon_name="zoom-in-symbolic",
            tooltip_text="Larger Text (Ctrl++)",
            action_name="app.font-size-increase",
            css_classes=["flat", "circular"],
        )
        # A binding (not a signal handler) so closed windows don't leak.
        app.bind_property(
            "font-size",
            reset,
            "label",
            GObject.BindingFlags.SYNC_CREATE,
            lambda _binding, size: f"{size:g} pt",
        )
        for btn in (smaller, reset, larger):
            self.append(btn)


class ViewerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(
            application=app, default_width=900, default_height=1000, title="Markdown Viewer"
        )
        self.md = app.md
        self.file = None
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

        # Right: main menu with the style selector and color schemes.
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

        self.stack = Gtk.Stack()
        self.stack.add_named(empty, "empty")
        self.stack.add_named(self.web, "doc")

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.add_top_bar(self.mermaid_banner)
        view.set_content(self.stack)
        self.set_content(view)
        self.update_web_background()

    def build_main_menu(self):
        menu = Gio.Menu()

        theme = Gio.Menu()
        item = Gio.MenuItem.new(None, None)
        item.set_attribute_value("custom", GLib.Variant.new_string("theme"))
        theme.append_item(item)
        menu.append_section(None, theme)

        font = Gio.Menu()
        item = Gio.MenuItem.new(None, None)
        item.set_attribute_value("custom", GLib.Variant.new_string("font-size"))
        font.append_item(item)
        font.append("_Font…", "app.choose-font")
        font.append("Use _Default Font", "app.reset-font")
        menu.append_section(None, font)

        schemes = Gio.Menu()
        for key, (label, _light, _dark) in SCHEMES.items():
            item = Gio.MenuItem.new(label, None)
            item.set_action_and_target_value("app.color-scheme-name", GLib.Variant.new_string(key))
            schemes.append_item(item)
        menu.append_section("Color Scheme", schemes)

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
        scheme changes don't flash white."""
        app = self.get_application()
        bg, _ = page_colors(app.scheme, Adw.StyleManager.get_default().get_dark())
        rgba = Gdk.RGBA()
        rgba.parse(bg)
        self.web.set_background_color(rgba)

    def restyle(self):
        self.update_web_background()
        if self.file:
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

    def load(self, gfile):
        self.file = gfile
        if self.monitor:
            self.monitor.cancel()
        # Monitoring a file actually watches its directory, so atomic saves
        # (write temp + rename, as Neovim and most editors do) are caught too.
        self.monitor = gfile.monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.monitor.connect("changed", self.on_file_changed)

        name = gfile.get_basename()
        self.set_title(name)
        self.title.set_title(name)
        parent = gfile.get_parent()
        folder = (parent.get_path() or parent.get_uri()) if parent else ""
        home = GLib.get_home_dir()
        if folder == home or folder.startswith(home + os.sep):
            folder = "~" + folder[len(home) :]
        self.title.set_subtitle(folder)

        Gtk.RecentManager.get_default().add_item(gfile.get_uri())
        self.lookup_action("reload").set_enabled(True)
        self.stack.set_visible_child_name("doc")
        self.render(0)

    # --- rendering ---------------------------------------------------------
    def render(self, scroll_y):
        try:
            _, data, _ = self.file.load_contents(None)
            text = data.decode("utf-8", errors="replace")
        except GLib.Error as e:
            text = f"**Could not read file:** {e.message}"
        tokens = self.md.parse(text)
        body = self.md.renderer.render(tokens, self.md.options, {})
        app = self.get_application()
        css = page_css(
            app.scheme, Adw.StyleManager.get_default().get_dark(), app.font_family, app.font_size
        )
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
        self.web.load_html(html, self.file.get_uri())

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
        if self.file:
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
            if self.file and target == self.file.get_uri() and "#" in uri:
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


class ViewerApp(Adw.Application):
    # Properties so the menu's size label can bind to them; "" = default font.
    font_family = GObject.Property(type=str, default="")
    font_size = GObject.Property(type=float, default=DEFAULT_FONT_SIZE)

    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.md = make_markdown()
        self.settings = Settings()
        self.scheme = self.settings.get("color-scheme-name", "adwaita")
        if self.scheme not in SCHEMES:
            self.scheme = "adwaita"
        self.font_family = self.settings.get("font", "")
        try:
            size = float(self.settings.get("font-size", DEFAULT_FONT_SIZE))
        except ValueError:
            size = DEFAULT_FONT_SIZE
        self.font_size = min(max(size, MIN_FONT_SIZE), MAX_FONT_SIZE)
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
        icons = os.path.join(os.path.dirname(os.path.realpath(__file__)), "data", "icons")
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
        Adw.StyleManager.get_default().connect("notify::dark", self.restyle_windows)

        scheme_action = Gio.SimpleAction.new_stateful(
            "color-scheme-name", GLib.VariantType("s"), GLib.Variant.new_string(self.scheme)
        )
        scheme_action.connect("change-state", self.on_scheme_changed)
        self.add_action(scheme_action)

        for name, callback in (
            ("about", self.show_about),
            ("shortcuts", self.show_shortcuts),
            ("quit", lambda *_: self.quit()),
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
        self.set_accels_for_action("win.reload", ["<Ctrl>r", "F5"])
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

    def do_open(self, files, _n, _hint):
        for f in files:
            win = ViewerWindow(self)
            win.load(f)
            win.present()

    # --- style & color scheme ----------------------------------------------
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

    def on_scheme_changed(self, action, value):
        action.set_state(value)
        self.scheme = value.get_string()
        self.settings.set("color-scheme-name", self.scheme)
        self.restyle_windows()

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
            ("Document", (("Open a File", "win.open"), ("Reload", "win.reload"))),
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


def main():
    return ViewerApp().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
