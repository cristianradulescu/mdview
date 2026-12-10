# mdview

A small Markdown viewer for GNOME, built with GTK 4, libadwaita and WebKitGTK.
It is a single Python script. The document reloads by itself whenever the file
changes on disk, so you can keep it open next to your editor while you write.

## Features

- A header bar like GNOME Text Editor's:
  - **Open** split button. The arrow lists your recent Markdown files.
  - The window title shows the file name and its folder.
  - The **main menu** lets you pick a light, dark or follow-system style, and
    opens the **Palette** dialog, which previews each color palette with a
    code sample. The light and the dark style each keep their own palette
    (Catppuccin Latte and Mocha, Dracula, Nord, Solarized, Gruvbox and more).
    The menu also has a text size row (− 16 pt +), a font picker for the
    document text, a choice between narrow text (a centered column) and
    wide text (the full window width), and **Keep Line Breaks** (on by
    default), which shows each line of a paragraph on its own line instead of
    joining them.
- Live reload that keeps your scroll position. It also catches the atomic saves
  that Neovim and most other editors do.
- Syntax highlighting for fenced code blocks, using Pygments.
- [Mermaid](https://mermaid.js.org/) diagrams in ` ```mermaid ` blocks, if
  you install Mermaid (see below). Without it, they show as source.
- CommonMark, plus what GitHub adds: tables, strikethrough, task lists,
  footnotes, alerts (`> [!NOTE]`, `> [!WARNING]`, ...), links for bare URLs
  and heading anchors, so `[link](#some-heading)` jumps to the heading.
- Links to other `.md` files open in the viewer. All other links open in your
  default browser.
- Markdown from standard input: `curl -s URL | mdview`.
- A preview for your editor: `mdview --window NAME --line N FILE` shows the
  file in a window of its own and scrolls it to a line, without taking the
  focus from the editor (see [Neovim](#neovim)).
- The style, the palette of each style, the font, the text size and the text
  width are saved
  between sessions.

## Requirements

Ubuntu 25.10 or newer (tested on 26.04 LTS). Ubuntu 24.04 ships libadwaita
1.5, which is too old: the viewer needs libadwaita 1.8 or newer.

| Package                   | Provides                                  |
|---------------------------|-------------------------------------------|
| `python3-gi`              | PyGObject, the GTK bindings for Python    |
| `gir1.2-gtk-4.0`          | GTK 4                                     |
| `gir1.2-adw-1`            | libadwaita: header bar, dialogs           |
| `gir1.2-webkit-6.0`       | WebKitGTK 6.0: displays the rendered page |
| `python3-markdown-it`     | Turning Markdown into HTML                |
| `python3-mdit-py-plugins` | Task lists, footnotes, heading anchors    |
| `python3-linkify-it`      | Links for bare URLs                       |
| `python3-pygments`        | Syntax highlighting                       |

## Installation

### 1. Install the dependencies

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 \
                 python3-markdown-it python3-mdit-py-plugins python3-linkify-it \
                 python3-pygments
```

### 2. Check the setup

```bash
python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); \
gi.require_version('WebKit','6.0'); import markdown_it, mdit_py_plugins, linkify_it, pygments; \
print('OK')"
```

If you get `ValueError: Namespace WebKit not available`, install
`gir1.2-webkit-6.0`.

### 3. Run it

From the source folder:

```bash
python3 -m mdview               # empty window, press Ctrl+O to open a file
python3 -m mdview notes.md      # open a file directly
python3 -m mdview a.md b.md     # each file opens in its own window
python3 -m mdview -l 120 a.md   # scroll to line 120 of a.md
python3 -m mdview -w notes b.md # show b.md in the window named "notes"
curl -s https://raw.githubusercontent.com/OWNER/REPO/main/README.md | python3 -m mdview
python3 -m mdview - < notes.md  # "-" reads standard input
```

A file that is already open isn't opened again: its window comes to the
front instead. With `--line` (`-l`), that window only scrolls to the line,
without being raised, so the editor that ran `mdview` keeps the focus.

`--window NAME` (`-w`) shows its one file in the window of that name: the
first call opens it, later ones load their file there (or, for the same file,
only scroll it) and leave it in the background. Closing the window drops its
name, and the next call opens a new one. `--focus` (`-f`) brings the window
to the front in every case, also with no file: `mdview -w notes -f`.

Piped text is read when no file is given, and `-` reads standard input
explicitly. It is shown once the input ends, as "Standard Input". It can't
be reloaded, and links and images with relative paths in it don't resolve.

### 4. Optional: Mermaid diagrams

Mermaid isn't bundled. To draw ` ```mermaid ` blocks, install it globally
with npm, following Mermaid's
[installation guide](https://mermaid.js.org/intro/getting-started.html#_5-adding-mermaid-as-a-dependency)
(add `-g` to its `npm install` command). The viewer looks for it in
`/usr/local/lib/node_modules` and `/usr/lib/node_modules`.

To install it for the viewer only, without root:

```bash
npm install --prefix ~/.local/share/mdview mermaid
```

Without Mermaid, a
document with diagrams shows them as source, with a banner that explains how
to install it. After installing, reload the document (`Ctrl+R`).
Diagrams use Mermaid's own light and dark themes. Mermaid runs in strict
security mode, so diagram labels can't add scripts or `click` handlers.

### 5. Optional: add it to your system

```bash
make install     # installs to ~/.local; use PREFIX=... for elsewhere
make uninstall
```

This copies the viewer's Python package to `~/.local/lib/mdview`, adds a
`mdview` launcher to `~/.local/bin`, and installs a `.desktop` file and the app
icon, so Markdown Viewer shows up in the app grid and in Files' "Open With"
menu. To run `mdview` from a terminal, `~/.local/bin` must be on your `PATH`.
To make it the default app for Markdown files:

```bash
xdg-mime default io.github.cristianradulescu.MdView.desktop text/markdown
```

## Neovim

The viewer reloads the file whenever it is saved and keeps its place, so it
works as a live preview. With this in
`~/.config/nvim/after/ftplugin/markdown.lua`, `<leader>mp` opens a preview
window for this Neovim, or brings it to the front, at the line under the
cursor. From then on, the preview follows you: entering another Markdown
buffer shows it there, without taking the focus.

```lua
local function preview(focus)
  local cmd = { "mdview", "--window", "nvim-" .. vim.fn.getpid(),
                "--line", tostring(vim.api.nvim_win_get_cursor(0)[1]) }
  if focus then table.insert(cmd, "--focus") end
  table.insert(cmd, vim.fn.expand("%:p"))
  vim.fn.jobstart(cmd, { detach = true })
end

vim.keymap.set("n", "<leader>mp", function()
  vim.cmd("silent update")  -- save, so the preview shows the latest text
  vim.g.mdview_preview = true
  preview(true)
end, { buffer = true, desc = "Preview in mdview" })

local group = vim.api.nvim_create_augroup("mdview_preview", { clear = false })
vim.api.nvim_clear_autocmds({ group = group, buffer = 0 })
vim.api.nvim_create_autocmd("BufEnter", {
  group = group,
  buffer = 0,
  callback = function()
    if vim.g.mdview_preview then preview(false) end
  end,
})
```

The window name holds Neovim's process id, so each Neovim gets a preview of
its own, and a viewer window you opened yourself is never taken over.
`detach` keeps Neovim from waiting: the first `mdview` runs for as long as it
has windows open, and later ones hand their file to it and exit. To update the
preview as you type, also save on every change:

```lua
vim.api.nvim_create_autocmd({ "InsertLeave", "TextChanged" }, {
  group = group,
  buffer = 0,
  command = "silent! update",
})
```

The line is matched to the block (paragraph, heading, list item, code block,
table row, diagram) that starts on it or before it. A line inside a long code
block or paragraph lands in proportion between that block and the next.
Footnotes are shown at the end of the page, so lines of a footnote go there.
Raw HTML blocks have no line of their own, and go to the block before them.

## Development

```bash
make run FILE=notes.md  # run from the source tree
make check              # syntax check, ruff lint and format check
make format             # format with ruff and apply auto-fixes
```

`make lint` creates a `.venv` the first time, with `--system-site-packages` so
the apt-installed GTK bindings stay visible, and installs ruff into it.
Notable changes go in `CHANGELOG.md`.

## Keyboard shortcuts

| Shortcut          | Action                |
|-------------------|-----------------------|
| `Ctrl+O`          | Open a file           |
| `Shift+Ctrl+O`    | Open a recent file    |
| `Ctrl+R` / `F5`   | Reload                |
| `Ctrl+F`          | Find                  |
| `Ctrl+G`          | Next match            |
| `Shift+Ctrl+G`    | Previous match        |
| `j` / `k`         | Scroll down / up      |
| `g` / `G`         | Go to top / bottom    |
| `/`               | Find, Vim-style       |
| `n` / `N`         | Next / previous match |
| `Ctrl++`          | Larger text           |
| `Ctrl+-`          | Smaller text          |
| `Ctrl+0`          | Reset text size       |
| `F10`             | Main menu             |
| `Ctrl+?`          | Keyboard shortcuts    |
| `Ctrl+W`          | Close window          |
| `Ctrl+Q`          | Quit                  |

## Configuration

Your settings are saved in `~/.config/mdview/settings.ini`:

```ini
[main]
style=follow              # follow | light | dark
palette-light=adwaita     # a light palette, e.g. catppuccin-latte, solarized-light
palette-dark=adwaita-dark # a dark palette, e.g. catppuccin-mocha, dracula, nord
font=                     # font family name; empty = default (Ubuntu, Cantarell, …)
font-size=16              # points, 8–48
page-width=narrow         # narrow (centered column) | wide (full window)
line-breaks=true          # false: join the lines of a paragraph, as GitHub does for files
```

You can change all of these from the main menu, so you don't need to edit this
file. Palette names are the keys of `PALETTES` in `mdview/palettes.py`. The font setting applies to the document text. Code blocks keep a
monospace font, but they follow the text size.

To add a palette, add an entry to `PALETTES` in `mdview/palettes.py`: a key,
the name shown in the dialog, a [Pygments style](https://pygments.org/styles/)
and whether it is a dark palette.
Run `python3 -c "from pygments.styles import get_all_styles; print(sorted(get_all_styles()))"`
to list the styles installed on your system.
