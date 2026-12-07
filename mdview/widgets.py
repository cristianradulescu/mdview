"""Custom widgets of the main menu."""

from gi.repository import Adw, GLib, GObject, Gtk

# GTK styling for the light/dark/follow circles, adapted from GNOME Text Editor,
# for the command in the Mermaid install dialog and for the status bar.
APP_CSS = """
.command { padding: 9px 12px; }
.status-bar { padding: 3px 12px; }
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
