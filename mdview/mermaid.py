"""Mermaid diagrams: where the library is looked for and the scripts that run it."""

import os

from gi.repository import GLib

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
    if (pre.dataset.line) div.dataset.line = pre.dataset.line;  // for --line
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


def has_mermaid(tokens):
    return any(t.type == "fence" and t.info.split()[:1] == ["mermaid"] for t in tokens)
