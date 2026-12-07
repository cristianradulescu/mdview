"""Color palettes and the CSS of the rendered page."""

from pygments.formatters import HtmlFormatter
from pygments.style import Style
from pygments.styles import get_style_by_name
from pygments.token import (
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

from .markdown import ALERTS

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


# Color palettes: key -> (label, Pygments style name or Style class, dark).
# The light style uses one of the light palettes and the dark style one of the
# dark ones; each style remembers its own. Keys are also CSS class names.
# The Adwaita palettes keep the page in libadwaita colors and only style code.
PALETTES = {
    "adwaita": ("Adwaita", "default", False),
    "adwaita-dark": ("Adwaita Dark", "native", True),
    "catppuccin-latte": ("Catppuccin Latte", catppuccin_style("latte"), False),
    "catppuccin-mocha": ("Catppuccin Mocha", catppuccin_style("mocha"), True),
    "dracula": ("Dracula", "dracula", True),
    "friendly": ("Friendly", "friendly", False),
    "github-dark": ("GitHub Dark", "github-dark", True),
    "gruvbox-light": ("Gruvbox Light", "gruvbox-light", False),
    "gruvbox-dark": ("Gruvbox Dark", "gruvbox-dark", True),
    "monokai": ("Monokai", "monokai", True),
    "nord": ("Nord", "nord", True),
    "one-dark": ("One Dark", "one-dark", True),
    "paraiso-light": ("Paraíso Light", "paraiso-light", False),
    "paraiso-dark": ("Paraíso Dark", "paraiso-dark", True),
    "solarized-light": ("Solarized Light", "solarized-light", False),
    "solarized-dark": ("Solarized Dark", "solarized-dark", True),
    "stata-light": ("Stata Light", "stata-light", False),
    "stata-dark": ("Stata Dark", "stata-dark", True),
    "tango": ("Tango", "tango", False),
    "xcode": ("Xcode", "xcode", False),
}
DEFAULT_PALETTE = {False: "adwaita", True: "adwaita-dark"}
ADWAITA_PAGE = {False: ("#ffffff", "rgba(0,0,0,.8)"), True: ("#1e1e1e", "#ffffff")}
LINK_COLOR = {False: "#1c71d8", True: "#78aeed"}

# Document font: a chosen family goes in front of this fallback stack.
DEFAULT_FONTS = 'Ubuntu, Cantarell, "Noto Sans", sans-serif'
DEFAULT_FONT_SIZE = 16.0  # points
MIN_FONT_SIZE, MAX_FONT_SIZE = 8.0, 48.0

BASE_CSS = """
:root { color-scheme: %(scheme)s; }
html { background: %(bg)s; color: %(fg)s; }
body { max-width: %(width)s; margin: 2rem auto; padding: 0 1.5rem;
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
/* Find: every match, then the current one (the selection). 99%% opaque, as WebKit
   dims a fully opaque selection color. */
::highlight(find-match) { background-color: #f6d32d; color: #000; }
html.finding ::selection { background: rgb(255 120 0 / 99%%); color: #000; }
"""


def is_dark(palette):
    return PALETTES[palette][2]


def palette_style(palette):
    """The palette's Pygments Style class."""
    style = PALETTES[palette][1]
    return get_style_by_name(style) if isinstance(style, str) else style


def page_colors(palette):
    """(background, foreground) for the document page."""
    dark = is_dark(palette)
    if palette in DEFAULT_PALETTE.values():  # Adwaita
        return ADWAITA_PAGE[dark]
    style = palette_style(palette)
    fg = style.style_for_token(Token.Text)["color"]
    return style.background_color, f"#{fg}" if fg else ADWAITA_PAGE[dark][1]


def css_font_stack(family):
    if not family:
        return DEFAULT_FONTS
    quoted = family.replace("\\", "\\\\").replace('"', '\\"').replace("<", "\\3c ")
    return f'"{quoted}", {DEFAULT_FONTS}'


def page_css(palette, font_family, font_size, wide=False):
    """wide: the text fills the window instead of a centered column."""
    dark = is_dark(palette)
    bg, fg = page_colors(palette)
    css = BASE_CSS % {
        "scheme": "dark" if dark else "light",
        "bg": bg,
        "fg": fg,
        "link": LINK_COLOR[dark],
        "font": css_font_stack(font_family),
        "size": font_size,
        "width": "none" if wide else "52rem",
    }
    for kind, (_title, light, dark_color) in ALERTS.items():
        color = dark_color if dark else light
        css += (
            f"blockquote.alert-{kind} {{ border-left-color: {color}; }}"
            f".alert-{kind} .alert-title {{ color: {color}; }}"
        )
    style = palette_style(palette)
    # Pygments' own block background is dropped (the rule above wins on
    # specificity), so code blocks are a subtle tint of the page instead.
    return (
        css
        + HtmlFormatter(style=style).get_style_defs(".hl")
        + "pre.hl { background: rgba(127,127,127,.12); }"
    )
