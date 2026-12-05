"""The Palette dialog: a grid of cards previewing each palette, like GNOME
Terminal's palette picker. It only shows the current style's palettes."""

import functools
import html

from gi.repository import Adw, Gdk, GLib, Gtk, Pango
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Comment, Keyword, Name, Number, Operator, String

from .palettes import PALETTES, is_dark, page_colors, palette_style

# Short lines: a card is about 200 px wide.
SAMPLE = """@cache
def greet(n=3):
  # say hello
  s = "hi" * n
  return len(s)"""

# Swatches under the sample: the first distinct colors of these tokens.
SWATCH_TOKENS = (
    Keyword,
    Name.Function,
    String,
    Number,
    Name.Class,
    Name.Builtin,
    Name.Decorator,
    Operator,
    Comment,
)
MAX_SWATCHES = 6

CARD_CSS = """
.palette-grid { padding: 6px 18px 18px; }
button.palette-card {
  padding: 12px; border-radius: 12px; background-image: none;
  box-shadow: inset 0 0 0 1px alpha(currentColor, .15);
}
button.palette-card:hover { box-shadow: inset 0 0 0 1px alpha(currentColor, .4); }
button.palette-card:checked { box-shadow: inset 0 0 0 2px @accent_bg_color; }
.palette-card .palette-name { font-weight: bold; }
.palette-card .palette-sample { font-size: .9em; }
.palette-card .palette-check {
  opacity: 0; padding: 2px; border-radius: 9999px;
  background-color: @accent_bg_color; color: @accent_fg_color;
}
.palette-card:checked .palette-check { opacity: 1; }
.palette-card .swatch { min-width: 22px; min-height: 14px; border-radius: 4px; }
"""


def swatch_colors(palette):
    style = palette_style(palette)
    colors = []
    for token in SWATCH_TOKENS:
        color = style.style_for_token(token)["color"]
        if color and f"#{color}" not in colors:
            colors.append(f"#{color}")
    return colors[:MAX_SWATCHES]


def sample_markup(palette):
    """SAMPLE as Pango markup, colored by the palette's Pygments style."""
    style = palette_style(palette)
    out = []
    for token, text in lex(SAMPLE, PythonLexer(ensurenl=False)):
        s = style.style_for_token(token)
        attrs = []
        if s["color"]:
            attrs.append(f'foreground="#{s["color"]}"')
        if s["bold"]:
            attrs.append('weight="bold"')
        if s["italic"]:
            attrs.append('style="italic"')
        text = html.escape(text, quote=False)
        out.append(f"<span {' '.join(attrs)}>{text}</span>" if attrs else text)
    return "".join(out)


@functools.cache
def load_css():
    """Card styling, with each palette's page colors and swatches. Loaded the
    first time the dialog opens."""
    rules = [CARD_CSS]
    for key in PALETTES:
        bg, fg = page_colors(key)
        card = f"button.palette-{key}"
        states = ", ".join(f"{card}{state}" for state in ("", ":hover", ":checked", ":active"))
        rules.append(f"{states} {{ background-color: {bg}; color: {fg}; }}")
        for i, color in enumerate(swatch_colors(key)):
            rules.append(f".palette-{key} .swatch-{i} {{ background-color: {color}; }}")
    provider = Gtk.CssProvider()
    provider.load_from_string("\n".join(rules))
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


class PaletteCard(Gtk.ToggleButton):
    """Name, highlighted sample and swatches, in the palette's own colors.
    Checked while app.palette's state is this palette."""

    def __init__(self, key):
        label = PALETTES[key][0]
        super().__init__(
            action_name="app.palette",
            action_target=GLib.Variant.new_string(key),
            css_classes=["palette-card", f"palette-{key}"],
        )
        self.update_property([Gtk.AccessibleProperty.LABEL], [label])

        top = Gtk.Box(spacing=6)
        top.append(
            Gtk.Label(
                label=label,
                xalign=0,
                hexpand=True,
                ellipsize=Pango.EllipsizeMode.END,
                css_classes=["palette-name"],
            )
        )
        top.append(Gtk.Image(icon_name="object-select-symbolic", css_classes=["palette-check"]))

        sample = Gtk.Label(
            label=sample_markup(key),
            use_markup=True,
            xalign=0,
            css_classes=["monospace", "palette-sample"],
        )

        swatches = Gtk.Box(spacing=6)
        for i in range(len(swatch_colors(key))):
            swatches.append(Gtk.Box(css_classes=["swatch", f"swatch-{i}"]))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for child in (top, sample, swatches):
            box.append(child)
        self.set_child(box)


class PaletteDialog(Adw.Dialog):
    """Picks app.palette. Switches between the light and the dark palettes
    when the style changes while it's open."""

    def __init__(self):
        super().__init__(title="Palette", content_width=660, content_height=600)
        load_css()

        self.window_title = Adw.WindowTitle(title="Palette")
        header = Adw.HeaderBar(title_widget=self.window_title)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        for dark in (False, True):
            grid = Gtk.FlowBox(
                homogeneous=True,
                min_children_per_line=2,
                max_children_per_line=3,
                selection_mode=Gtk.SelectionMode.NONE,
                row_spacing=12,
                column_spacing=12,
                valign=Gtk.Align.START,
                css_classes=["palette-grid"],
            )
            for key in PALETTES:
                if is_dark(key) == dark:
                    # The card takes focus, not the FlowBox child around it.
                    grid.append(Gtk.FlowBoxChild(child=PaletteCard(key), focusable=False))
            scroller = Gtk.ScrolledWindow(
                hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, child=grid
            )
            self.stack.add_named(scroller, "dark" if dark else "light")

        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(header)
        self.set_child(view)

        style_manager = Adw.StyleManager.get_default()
        handler = style_manager.connect("notify::dark", self.on_dark_changed)
        self.connect("closed", lambda *_: style_manager.disconnect(handler))
        self.on_dark_changed(style_manager)

    def on_dark_changed(self, style_manager, *_):
        dark = style_manager.get_dark()
        self.stack.set_visible_child_name("dark" if dark else "light")
        self.window_title.set_subtitle("Dark Style" if dark else "Light Style")
