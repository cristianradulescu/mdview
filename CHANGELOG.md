# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-10

### Added

- Keep Line Breaks in the main menu, on by default: each line break in a
  paragraph is kept, as GitHub does in comments, so notes such as `Key: value`
  lines show one per line. Turn it off to join the lines of a paragraph into
  one, as GitHub does for files. The choice is saved.
- `Shift+Ctrl+O` opens the list of recent files, the Open button's menu; pick
  one with the arrow keys and `Enter`.
- `mdview --line N FILE` (or `-l N`) scrolls to line N of the file, for
  previewing from an editor. The page goes to the paragraph, heading, list
  item, table row or diagram that line is part of, and inside a long code
  block to about the right place. The README shows how to set it up in Neovim.
- `mdview --window NAME FILE` (or `-w NAME`) shows the file in the window of
  that name, opened by the first call. Later calls load their file there
  without raising it, so an editor can keep one preview window that follows
  the file being edited.
- `--focus` (or `-f`) brings the window to the front, also when it would only
  be updated.

### Changed

- Opening a file that is already open, from the command line or the Files
  app, brings its window to the front instead of opening a second one. With
  `--line` the window only scrolls, without being raised, so the editor keeps
  the focus.

## [0.2.0] - 2026-12-07

### Added

- Narrow and wide text in the main menu. Narrow keeps the text in a centered
  column, as before; wide lets it fill the whole window. The choice is saved.
- Vim-style scrolling: `j` scrolls down and `k` scrolls up; `g` goes to the top
  and `G` to the bottom.
- Find in the document: `Ctrl+F` or the search button in the header bar opens
  a find bar that counts the matches and highlights them in yellow, and the
  current one in orange, on every palette. `Enter` or `Ctrl+G` goes to the next
  match, `Shift+Enter` or `Shift+Ctrl+G` to the previous one,
  and `Escape` closes the bar. Matching ignores case. Vim-style, `/` opens the
  bar too; there, `Enter` goes back to the page, where `n` and `N` go to the
  next and previous match.
- A status bar under the document: the number of lines and words and how far
  you've scrolled on the left, the time the document was loaded or last
  reloaded on the right.

## [0.1.0] - 2026-12-06

First version.

### Added

- Markdown rendering with CommonMark, tables and strikethrough.
- GitHub-flavored extras: task lists (`- [ ]` / `- [x]`), footnotes (`[^1]`),
  alerts (`> [!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`, `[!CAUTION]`),
  links for bare URLs (with a scheme, starting with `www.`, or e-mail
  addresses) and heading anchors, so `[link](#some-heading)` jumps to the
  heading. Needs `python3-mdit-py-plugins` and `python3-linkify-it`.
- Syntax highlighting for fenced code blocks, using Pygments.
- Mermaid diagrams in ` ```mermaid ` blocks, drawn with Mermaid's light or
  dark theme. Mermaid isn't bundled: install it globally with npm, or for the viewer only. Until then, diagrams
  show as source and a banner explains how to install it. A diagram with a
  syntax error shows as source with Mermaid's error message.
- Live reload when the file changes on disk, keeping the scroll position.
  Atomic saves (write a temporary file, then rename it) are caught too.
- Links to other Markdown files open in the viewer; all other links open in
  the default browser.
- Header bar modeled on GNOME Text Editor:
  - "Open" split button whose dropdown lists the 10 most recent Markdown files.
  - Window title with the file name and its folder.
  - Main menu with the light / dark / follow-system style selector.
- Color palettes, picked in a Palette dialog (main menu) that previews each
  one with a highlighted code sample and its colors. The light style and the
  dark style each keep their own palette, and the dialog shows only the
  current style's palettes. Light: Adwaita, Catppuccin Latte, Friendly,
  Gruvbox Light, Paraíso Light, Solarized Light, Stata Light, Tango and Xcode.
  Dark: Adwaita Dark, Catppuccin Mocha, Dracula, GitHub Dark, Gruvbox Dark,
  Monokai, Nord, One Dark, Paraíso Dark, Solarized Dark and Stata Dark.
- Markdown from standard input: `curl -s URL | mdview` or `mdview -`. If
  the viewer is already running, the text opens there in a new window.
- Font picker for the document text and a text size row (8–48 pt), with
  `Ctrl++`, `Ctrl+-` and `Ctrl+0` shortcuts.
- Empty-window page with an "Open…" button.
- Keyboard Shortcuts dialog (`Ctrl+?`) and About dialog, with links to the
  project's GitHub page and issue tracker.
- App icon: the Markdown mark on an Adwaita blue tile. `make install`
  installs it, and the About dialog and app grid show it.
- Settings saved in `~/.config/mdview/settings.ini`.
- Project files: `pyproject.toml`, `Makefile` (`run`, `check`, `lint`,
  `format`, `install`, `uninstall`), `.editorconfig`, `.gitignore` and a
  `.desktop` file.

### Fixed

- Long unbroken text, such as URLs, wraps instead of making the whole page
  scroll sideways.

### Security

- Scripts in documents never run: the WebView no longer executes JavaScript
  from page markup.
- The viewer no longer follows navigations it didn't start, such as
  `<meta http-equiv="refresh">`, form submissions or new windows.
- Only `http`, `https` and `mailto` links open outside the viewer. Links to
  local files that aren't Markdown show the file in its folder instead of
  opening it, and links with other schemes are ignored.

[Unreleased]: https://github.com/cristianradulescu/mdview/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/cristianradulescu/mdview/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/cristianradulescu/mdview/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/cristianradulescu/mdview/releases/tag/v0.1.0
