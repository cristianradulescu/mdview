"""The Markdown parser: CommonMark plus GitHub's extras, with Pygments."""

import html
import re

from linkify_it import LinkifyIt
from markdown_it import MarkdownIt
from markdown_it.token import Token as MdToken
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from pygments import highlight as pyg_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

# GitHub alerts: "> [!NOTE]" and friends. Title, light color, dark color.
ALERTS = {
    "note": ("Note", "#0969da", "#4493f8"),
    "tip": ("Tip", "#1a7f37", "#3fb950"),
    "important": ("Important", "#8250df", "#ab7df8"),
    "warning": ("Warning", "#9a6700", "#d29922"),
    "caution": ("Caution", "#d1242f", "#f85149"),
}
ALERT_RE = re.compile(rf"\[!({'|'.join(ALERTS)})\][ \t]*(?:\n|$)", re.IGNORECASE)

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


def source_lines(state):
    """Core rule: each block element gets the source line it starts on (from 0)
    as data-line, so the page can scroll to a line of the file (`--line`)."""
    for tok in state.tokens:
        if tok.map and tok.block and tok.nesting >= 0:
            tok.attrSet("data-line", str(tok.map[0]))


def render_fence(self, tokens, idx, options, env):
    """Fences whose highlighting starts with "<pre" are used as they are,
    without the token's attributes: put data-line on the <pre> here."""
    out = self.fence(tokens, idx, options, env)
    line = tokens[idx].attrGet("data-line")
    if line is not None and out.startswith("<pre"):
        out = f'<pre data-line="{line}"' + out[4:]
    return out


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
    md.core.ruler.after("github_alerts", "source_lines", source_lines)
    md.add_render_rule("fence", render_fence)
    # "[1]" every time, as on GitHub: the plugin numbers repeats "[1:1]".
    md.add_render_rule(
        "footnote_caption",
        lambda _self, tokens, idx, _opts, _env: f"[{tokens[idx].meta['id'] + 1}]",
    )
    return md


def count_words(tokens):
    """Words of the text a reader sees: paragraphs, headings, cells and code,
    without the Markdown syntax around them or the targets of links."""
    words = 0
    for token in tokens:
        if token.type in ("fence", "code_block"):
            words += len(token.content.split())
        elif token.type == "inline":
            for child in token.children or ():
                if child.type in ("text", "code_inline"):
                    words += len(child.content.split())
    return words
