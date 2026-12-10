# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

mdview is a GNOME Markdown viewer, written as the Python package `mdview/` (see Modules below). It uses PyGObject with GTK 4, libadwaita (1.8+) and WebKitGTK 6.0, plus markdown-it-py (with mdit-py-plugins and linkify-it-py) and Pygments. There is no build step and no test suite. `README.md` lists the Ubuntu packages needed and how to install them. Ubuntu is the only supported target; it needs 25.10 or newer, for libadwaita 1.8.

## Commands

```bash
make run FILE=demo.md   # demo.md showcases every element mdview renders (extend it with new syntax); or: python3 -m mdview [file.md ...]; each file opens in its own window
make check              # compileall + `ruff check` + `ruff format --check` (creates .venv with ruff on first run)
make format             # ruff format + ruff check --fix
make install            # package to ~/.local/lib/mdview, launcher (data/mdview.in) to ~/.local/bin/mdview, .desktop file + icon
```

Ruff settings live in `pyproject.toml` (line length 100). The code is `ruff format`-ed; run `make format` after editing so `make check` passes.

The version is `__version__` in `mdview/__init__.py`; `pyproject.toml` reads it from there and the About dialog shows it. Record user-visible changes under `## [Unreleased]` in `CHANGELOG.md` (Keep a Changelog format).

On the dev machine (Ubuntu 26.04), the WebKit 6.0 typelib (`gir1.2-webkit-6.0`) may be missing. The app then fails at `gi.require_version("WebKit", "6.0")`. To test the GTK side without it, stub the `WebKit` module before importing `mdview`:

1. Patch `gi.require_version` so it skips `WebKit`.
2. Put a fake module in `sys.modules["gi.repository.WebKit"]`. Its `WebView` must be a `Gtk.Box` subclass that accepts a `settings` keyword, declares `decide-policy` and `load-changed` signals, and has `load_html`, `set_background_color`, `evaluate_javascript`, `get_find_controller` (an object with a `counted-matches` signal) and `get_user_content_manager` (an object with `register_script_message_handler`, `add_script`, `remove_all_scripts` and a `script-message-received::scroll` signal). The module also needs `Settings`, `PolicyDecisionType`, `NavigationType`, `LoadEvent`, `FindOptions`, and `UserScript.new_for_world` with `UserContentInjectedFrames` and `UserScriptInjectionTime`.

Use `Gtk.WidgetPaintable` with `get_renderer().render_texture(...).save_to_png()` to capture widgets or popovers as images for visual checks. Point `app.settings.path` at a scratch location so tests don't overwrite the user's real settings.

## Modules

- `__init__.py`: `__version__`, `APP_ID`, `PROJECT_URL`, and the `gi.require_version` calls. They run before any submodule imports from `gi.repository`, so submodules import GTK directly.
- `__main__.py`: `python3 -m mdview`.
- `app.py`: `ViewerApp` (shared state, app actions, font, recent files, About and Shortcuts dialogs) and `main()`.
- `window.py`: `ViewerWindow` (header bar, rendering, reload, Mermaid run, link policy), plus `MD_SUFFIXES`, `EXTERNAL_SCHEMES` and `PAGE_CSP`.
- `markdown.py`: `make_markdown()`, `github_alerts()`, `GithubLinkify`, `highlight_code()`, `count_words()`, `ALERTS`.
- `palettes.py`: `PALETTES`, the Catppuccin styles, `BASE_CSS`, font constants, `page_colors()` and `page_css()`.
- `palette_dialog.py`: `PaletteDialog` and its `PaletteCard`s.
- `mermaid.py`: the `MERMAID_*` constants and `has_mermaid()`.
- `settings.py`: `Settings`. `widgets.py`: `ThemeSelector`, `FontSizeRow` and `APP_CSS`.

Imports only go one way: `app` → `window` / `palette_dialog` → `widgets` / `palettes` / `mermaid` → `markdown`. `window` never imports `app`; it reaches the app through `self.get_application()`.

## Architecture

**App vs. window responsibilities.** `ViewerApp` holds everything shared by all windows:
- the Markdown renderer (`self.md`)
- the persisted `Settings` (a GLib.KeyFile at `~/.config/mdview/settings.ini`)
- one palette per style, `self.palettes` (`{dark: key}`); `self.palette` is the one for the current style
- the document font as GObject properties `font-family` (`""` means the default stack, `DEFAULT_FONTS`) and `font-size` (in points). A `notify::` handler on either one saves the settings, updates which font actions are enabled and re-renders every window. The menu's size label follows `font-size` through `bind_property`, not a signal handler, so closed windows don't leak.
- one `Gio.Menu` of recent files (`recent_menu`), rebuilt on `Gtk.RecentManager` "changed" and shared by every window's Open split button

Each `ViewerWindow` owns:
- its document: a file (`self.file`, with a `Gio.FileMonitor`) or text read from stdin (`self.text`); `has_document()` is true for either
- a `WebKit.WebView` inside a `Gtk.Stack`: an `Adw.StatusPage` while no file is open, the WebView once one is

**Actions.** Style, palette, text width and line breaks are stateful **app** actions:
- `app.color-scheme`: `follow` / `light` / `dark`
- `app.palette`: a key of `PALETTES`. Its state is always the current style's palette. Changing it stores the key for the style it belongs to (settings `palette-light` / `palette-dark`). On `Adw.StyleManager` `notify::dark`, `on_dark_changed()` sets the state to the other style's palette.
- `app.page-width`: `narrow` / `wide` (setting `page-width`), the "Narrow Text" / "Wide Text" radio items of the main menu. `page_css()` gives the body `max-width: 52rem` or `none`.
- `app.line-breaks`: a boolean, the "Keep Line Breaks" check item (setting `line-breaks`, on by default). It sets markdown-it's `breaks` option on the shared `self.md`, so soft line breaks render as `<br>`.

All four end in `restyle_windows()`, which makes every window re-render.

Per-document actions are **win** actions (`win.open`, `win.open-recent` with a URI string target, `win.show-recent` (pops up the Open split button's menu), `win.reload`, `win.find`, `win.find-next`, `win.find-previous`). This is why the shared recent menu can use `win.open-recent`: GTK resolves it against whichever window shows the menu.

**Command line and stdin.** The app has `HANDLES_COMMAND_LINE` (and `HANDLES_OPEN`), so `do_command_line()` runs in the primary instance for every `mdview …`, including one started later from another terminal: GLib forwards that process's arguments, working folder and stdin. Each argument gets a window: `-` calls `load_stream(command_line.get_stdin())`, anything else `create_file_for_arg()`. A file that's already open reuses its window (`window_for()`, also in `do_open()`): it's presented, or with `--line` only scrolled, so the editor that ran `mdview` keeps the focus. `--line` / `-l` is a main option (`add_main_option`): GLib parses it in the calling process and the primary reads it from `get_options_dict()`; `get_arguments()` holds only the files. `--window NAME` (`show_in_named_window()`) takes one file and shows it in the window whose `window_name` is NAME (`named_window()`; a closed window leaves `get_windows()`, so names need no cleanup): a new one is presented, an open one loads the file (unless it shows it already) without being presented. `--focus` presents the window in every case. `show_window()` applies `--line` and presents. `main()` adds `-` when there are no arguments and stdin is a pipe or a regular file (`stdin_has_input()`). A desktop launch has `/dev/null` there, which stays an empty window. `load_stream()` shows a spinner page, splices the stream into a `Gio.MemoryOutputStream`, and renders once it ends. `self.reading` drops the result if another document was opened meanwhile. `win.reload` is disabled for stdin text, but restyles still re-render it.

**Light/dark style.** Set it only through `Adw.StyleManager.set_color_scheme()`. Never write `org.gnome.desktop.interface color-scheme`; that setting changes the whole desktop, and an earlier version had that bug.

**Palettes and page styling.**
- `PALETTES` maps each key to a label, a Pygments style (a style name, or a `Style` class such as the Catppuccin ones built by `catppuccin_style()`; `palette_style()` resolves either) and whether it is dark. Keys double as CSS class names. Each style only uses palettes of its own kind; `DEFAULT_PALETTE` gives the Adwaita one for each.
- `page_css()` builds the CSS for the page: `BASE_CSS` (a `%`-format string, so a literal `%` must be written `%%`), then Pygments' `.hl` rules, then a final override that keeps code-block backgrounds a translucent tint over the page.
- The Adwaita palettes are special-cased in `page_colors()` to use libadwaita's own view colors. Every other palette takes the page background and text color from its Pygments style.
- `update_web_background()` sets the WebView's native background to the same color, so re-renders don't flash white.
- `PaletteDialog` (`app.choose-palette`, "Palette…" in the main menu) is an `Adw.Dialog` with one `Gtk.FlowBox` of `PaletteCard`s per style in a `Gtk.Stack`, switched on `notify::dark`. A card is a `Gtk.ToggleButton` on `app.palette` with its key as target, so GTK keeps the checked card in sync. Its sample is Pango markup from Pygments tokens (`sample_markup()`), not a WebView. The card colors and swatches are CSS built from every palette by `load_css()`, once, on first open.

**Rendering and reload.**
- `render()` re-reads the file (or uses `self.text`) and builds a complete HTML document. It loads that document with `load_html(html, page_uri())`; the file URI as base makes relative images and links resolve. Text from stdin uses `about:blank` (`STDIN_URI`).
- Scroll position survives re-renders: `reload_keep_scroll()` reads `window.scrollY` through `evaluate_javascript`, `render()` stores it in `self.scroll_to`, and `on_load_changed` scrolls back on `LoadEvent.FINISHED`.
- Documents are untrusted (downloaded READMEs). The WebView runs with `enable_javascript_markup=False`, so `<script>`, `on*=` handlers and `javascript:` URLs in the page never run, while the app's own `evaluate_javascript()` calls still do. Don't put `<script>` tags in the generated HTML; they won't run. Raw HTML in Markdown is otherwise allowed. `PAGE_CSP` additionally blocks plugins, forms and `<base>`.
- File monitor events (`CHANGES_DONE_HINT` / `CREATED`) are debounced with a 150 ms timeout. Monitoring the file this way also catches atomic saves, where an editor writes a temp file and renames it over the original.
- `make_markdown()` builds the parser: CommonMark plus GitHub's extras. Tables, strikethrough and linkify are markdown-it rules. Task lists, footnotes and heading ids (`anchors_plugin`) come from mdit-py-plugins. Alerts (`> [!NOTE]` …) are our own core rule, `github_alerts()`: it runs before inline parsing, adds `alert alert-<kind>` to a top-level blockquote and swaps the marker line for an `html_block` title. Their colors come from `ALERTS` and are added in `page_css()`. `GithubLinkify` keeps only bare URLs with a scheme or starting with `www.` (and e-mail addresses): plain fuzzy domains would turn `README.md` into a link, since `.md` is a TLD.
- `source_lines()`, a core rule after `github_alerts`, puts `data-line` (the block's first source line, from 0) on every block token. `render_fence()` copies it onto the `<pre>` of fences, whose highlighted output markdown-it uses without the token's attributes; `MERMAID_RUN` copies it onto the diagram's `div`. Raw HTML blocks can't carry it.
- `highlight_code()` is the markdown-it `highlight` hook. It returns a full `<pre class="hl">` block (markdown-it uses output that starts with `<pre` as-is), or `""` to fall back to plain rendering.

**Mermaid diagrams.** The library is not bundled; `ViewerApp.mermaid_script()` looks for `mermaid/dist/mermaid.min.js` under `MERMAID_PATHS` (npm locations) on every render, and caches it as a `WebKit.UserScript` keyed by path and mtime.
- `highlight_code()` turns a `mermaid` fence into `<pre class="mermaid">` holding the escaped source; that is also the fallback when Mermaid is missing, in which case `render()` reveals the window's `Adw.Banner` (its button opens a dialog linking Mermaid's install guide, with the mdview-only command `MERMAID_INSTALL`).
- When the page has diagrams and the library is found, `render()` adds the library to the WebView's `UserContentManager` (removed again for every other page) and `MERMAID_PENDING_CSS` to hide the source until it's drawn.
- Everything runs in the `MERMAID_WORLD` script world, apart from the page. A named world only keeps its globals while a `UserScript` holds it: a library loaded with `evaluate_javascript` alone would be gone by the next call. The library would also draw on load by itself, so the user script ends with `startOnLoad: false`.
- On `LoadEvent.FINISHED`, `run_mermaid()` calls `MERMAID_RUN` with `call_async_javascript_function` (it awaits the promise): `securityLevel: "strict"`, theme `default` or `dark` (stock Mermaid themes, not the page's palette), each `pre` replaced by a `div.mermaid` with the SVG, or marked `.failed` with a `.mermaid-error` note. The scroll position is restored there, after the page height has changed. `load_serial` lets a late callback tell whether its page is still the current one.

**Going to a line** (`mdview --line N`, for editor previews). `show_line()` stores the line in `self.goto_line` and runs `GOTO_LINE_JS` right away if `self.page_ready`, else once the page is: `page_drawn()` runs it after `on_load_changed` (no diagrams) or `on_mermaid_done` (diagrams change the layout), and it wins over the saved scroll position. `page_ready` goes false in `set_document()`, `render()` and already in `reload_keep_scroll()`, whose `scrollY` read would otherwise put back the old position over a line asked for meanwhile. The script goes to the last `[data-line]` at or before the line (the innermost one on the same line), interpolating towards the next one for a line inside a block, unless that one is above it on the page (footnotes are moved to the end).

**Find.** A `Gtk.SearchBar` (`self.find_bar`) under the header bar, driven by the WebView's `WebKit.FindController` (`self.finder`), with `FIND_OPTIONS` (any case, wrap around).
- `win.find` (Ctrl+F) opens it and selects the entry's text; the header bar's search toggle button is bound to its `search-mode-enabled`. Both are disabled while there's no document.
- `search-changed` runs `find()`: `search()` highlights and selects the first match, `count_matches()` fills the count label through `counted-matches` (`MAX_MATCHES` or more show as "1000+").
- Enter / `win.find-next` (Ctrl+G) and Shift+Enter / `win.find-previous` (Shift+Ctrl+G) call `search_next()` / `search_previous()`, or `find()` first if the entry's text hasn't been searched yet (`search-changed` is delayed).
- Vim-style keys in `on_key_pressed()` (`FIND_KEYS`, skipped like the scroll keys while typing): `/` calls `show_find(from_slash=True)`, after which Enter (`on_find_activate()`) searches and gives the focus back to the page instead of stepping; `n` / `N` step while `win.find-next` is enabled, that is while the bar is open with text.
- Escape closes the bar: in the entry through `connect_entry()`, in the page through a capture-phase controller on the WebView (not on the window, whose controllers also see keys typed in popovers). Closing clears the entry (GtkSearchBar does that) and the highlights.
- WebKit's own match highlighting barely shows on dark pages, so mdview draws its own. `mark_finding()` runs `FIND_HIGHLIGHT_JS` in `FIND_WORLD` whenever the search text, the bar or the page changes. While the bar is open with text, the script collects every match with `window.find()`, the same matching WebKit's find uses, and puts them in the `find-match` custom highlight (yellow). It then restores the selection and scroll position. It also puts the `finding` class on `<html>`, so `html.finding ::selection` turns the current match, which is the selection, orange. Both colors are in `BASE_CSS`. The selection color is 99% opaque on purpose: WebKit dims fully opaque selection colors.
- A re-render drops the selection; `on_load_changed` recounts and re-highlights, but doesn't select a match, so a live reload doesn't jump to the first one.

**Status bar.** The bottom bar of the window's `Adw.ToolbarView`, revealed while there's a document (`set_document()`).
- Left: `self.stats` ("N lines · N words"), set by `render()` from the source's lines and `count_words(tokens)` (text, inline code and code blocks, not the Markdown syntax), then " · N%" once the page reports its scroll progress.
- The progress comes from `SCROLL_PROGRESS_JS`, a `UserScript` in its own world (`STATUS_WORLD`), added again after every `remove_all_scripts()`. On scroll, resize and body size changes (images, Mermaid) it posts the percentage to the `scroll` script message handler, which `on_scroll_message()` receives. A page that fits without scrolling is 100%.
- Right: "Loaded <time>" or "Reloaded <time>" (`%X`, the locale's time). `load()` / `on_stream_read()` and `reload_document()` (`win.reload`, file changes) set `self.loaded_as`, and the next `render()` stamps it. Restyles go straight to `reload_keep_scroll()` and leave the time alone.

**Links and navigation.** `on_decide_policy` denies by default. The only navigations allowed in the WebView are the single load that `render()` flags with `self.expect_load`, and `#anchor` clicks within the current page (`page_uri()`). Meta refresh, forms, iframes and new windows are all ignored. Link clicks go to `open_link()`:
- A local `.md` file (`MD_SUFFIXES`) loads in the current window.
- Any other local file is shown in its folder through `Gtk.FileLauncher.open_containing_folder`, never opened with its default app.
- `EXTERNAL_SCHEMES` (`http`, `https`, `mailto`) open through `Gtk.UriLauncher`.
- Every other scheme is ignored.

**Header bar (modeled on GNOME Text Editor).**
- Start: an `Adw.SplitButton` "Open". Its menu is the shared recent-files menu.
- Title: an `Adw.WindowTitle` showing the file name, with the folder (shortened with `~`) as subtitle.
- End: the find toggle button, then (outermost) a primary `Gtk.MenuButton`. The menu button's popover is a `Gtk.PopoverMenu` built from a `Gio.Menu`. Two menu items carry the `custom` attribute, `"theme"` (followed by "Palette…") and `"font-size"`, and `popover.add_child()` fills them with `ThemeSelector` and `FontSizeRow`. `app.choose-font` opens `Gtk.FontDialog.choose_family`, which picks only the family; size has its own actions (`app.font-size-increase` / `-decrease` / `-reset`).
- `ThemeSelector`'s round buttons are styled by `APP_CSS`, which is loaded once in `do_startup`.

**Menu labels.** `Gio.Menu` labels treat `_` as a mnemonic marker. Pass file names through `menu_label()`, which escapes it.
