"""Modern Libadwaita interface for Cajlatland Switcher."""
import configparser
import json
import os
import sqlite3
import subprocess
import tempfile
import tomllib
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

import excluded

UNIT = "cajlatland-switcher.service"
REPO = "https://github.com/cajlat1kkk/cajlatland-switcher"
CONFIG_PATH = (
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    / "cajlatland-switcher"
    / "switcher.ini"
)
STATE_DB = (
    Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    / "cajlatland-switcher"
    / "exceptions.sqlite3"
)
ENGINE_BIN = (
    Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    / "cajlatland-switcher"
    / "build"
    / "release"
    / "cajlatland-switcher"
)
ICON_PATH = Path(__file__).with_name("integration") / "cajlatland-switcher.svg"

try:
    with Path(__file__).with_name("Cargo.toml").open("rb") as manifest:
        VERSION = tomllib.load(manifest)["package"]["version"]
except FileNotFoundError:
    VERSION = "0.1.0"


CSS = b"""
.hero-card {
    background-color: @card_bg_color;
    border: 1px solid alpha(@borders, 0.85);
    border-radius: 16px;
    padding: 18px 20px;
    transition: border-color 180ms ease, background-color 180ms ease;
}
.hero-card.state-on {
    border-color: alpha(@success_color, 0.48);
    background-image: linear-gradient(
        135deg,
        alpha(@success_color, 0.08),
        alpha(@card_bg_color, 0.0) 58%
    );
}
.hero-card.state-paused {
    border-color: alpha(@warning_color, 0.50);
    background-image: linear-gradient(
        135deg,
        alpha(@warning_color, 0.09),
        alpha(@card_bg_color, 0.0) 58%
    );
}
.hero-title {
    font-size: 19px;
    font-weight: 700;
    letter-spacing: -0.2px;
}
.hero-sub {
    font-size: 12.5px;
    opacity: 0.72;
}
.status-pill {
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11.5px;
    font-weight: 700;
}
.status-pill.state-on {
    background-color: alpha(@success_color, 0.16);
    color: @success_color;
}
.status-pill.state-paused {
    background-color: alpha(@warning_color, 0.18);
    color: @warning_color;
}
.status-pill.state-off {
    background-color: alpha(@window_fg_color, 0.10);
    color: alpha(@window_fg_color, 0.65);
}
.playground-box {
    background-color: alpha(@window_bg_color, 0.72);
    border: 1px solid alpha(@borders, 0.8);
    border-radius: 12px;
    transition: border-color 150ms ease;
}
.playground-box:focus-within {
    border-color: @accent_color;
}
.playground-box textview,
.playground-box textview text {
    background-color: transparent;
    color: @window_fg_color;
    font-size: 14px;
}
.demo-chip {
    border-radius: 999px;
    padding: 3px 11px;
    min-height: 26px;
    font-size: 12px;
    font-family: monospace;
    background-color: alpha(@window_fg_color, 0.07);
    border: 1px solid alpha(@borders, 0.55);
}
.demo-chip:hover {
    background-color: alpha(@accent_color, 0.18);
    border-color: alpha(@accent_color, 0.6);
}
.preview-banner {
    background-color: alpha(@accent_color, 0.12);
    border: 1px solid alpha(@accent_color, 0.32);
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 13px;
}
.keycap {
    background-color: alpha(@window_fg_color, 0.08);
    border: 1px solid alpha(@borders, 0.9);
    border-bottom-width: 2px;
    border-radius: 7px;
    padding: 2px 9px;
    font-family: monospace;
    font-size: 12px;
    font-weight: 700;
}
.app-running-badge {
    background-color: alpha(@accent_color, 0.16);
    color: @accent_color;
    border-radius: 999px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
.count-badge {
    background-color: alpha(@window_fg_color, 0.09);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}
.section-card {
    background-color: @card_bg_color;
    border: 1px solid alpha(@borders, 0.75);
    border-radius: 14px;
    padding: 14px 16px;
}
"""


def preferences():
    cfg = configparser.ConfigParser()
    keys = ("enabled", "layout", "typos", "single", "double", "chord")
    try:
        cfg.read(CONFIG_PATH)
        return {k: cfg.getboolean("Switcher", k, fallback=True) for k in keys}
    except (ValueError, configparser.Error):
        return {k: (k != "enabled") for k in keys}


def save_preferences(values):
    cfg = configparser.ConfigParser()
    cfg["Switcher"] = {k: str(v).lower() for k, v in values.items()}
    CONFIG_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=CONFIG_PATH.parent, delete=False) as f:
        cfg.write(f, space_around_delimiters=False)
    os.replace(f.name, CONFIG_PATH)


def service_active():
    return subprocess.run(
        ["systemctl", "--user", "is-active", "--quiet", UNIT],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0


def pause_file():
    return Path(GLib.get_user_runtime_dir()) / "cajlatland-switcher.paused"


def is_paused():
    return pause_file().exists()


def learned_stats():
    if not STATE_DB.exists():
        return 0, 0
    try:
        with sqlite3.connect(STATE_DB) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            permanent = (
                conn.execute("SELECT COUNT(*) FROM ignored").fetchone()[0]
                if "ignored" in tables
                else 0
            )
            pending = (
                conn.execute("SELECT COUNT(*) FROM rejections WHERE count < 2").fetchone()[0]
                if "rejections" in tables
                else 0
            )
            return permanent, pending
    except sqlite3.Error:
        return 0, 0


def clear_learned():
    if not STATE_DB.exists():
        return
    with sqlite3.connect(STATE_DB) as conn:
        for table in ("ignored", "rejections"):
            conn.execute(f"DELETE FROM {table}" if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone() else "SELECT 1")


def preview_engine(sample):
    if not ENGINE_BIN.is_file():
        return None
    try:
        out = subprocess.check_output(
            [str(ENGINE_BIN), "correct"],
            input=sample,
            text=True,
            timeout=0.5,
        )
        return out
    except (OSError, subprocess.SubprocessError):
        return None


def make_keycap(text):
    lbl = Gtk.Label(label=text, css_classes=["keycap"])
    lbl.set_valign(Gtk.Align.CENTER)
    return lbl


def build_window(app):
    existing = app.get_active_window()
    if existing:
        existing.present()
        return

    values = preferences()

    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    win = Adw.ApplicationWindow(application=app, title="Cajlatland Switcher")
    win.set_icon_name("cajlatland-switcher")
    win.set_default_size(700, 610)
    win.set_size_request(520, 480)

    toast_overlay = Adw.ToastOverlay()
    win.set_content(toast_overlay)

    toolbar_view = Adw.ToolbarView()
    toast_overlay.set_child(toolbar_view)

    def show_toast(msg):
        toast = Adw.Toast.new(msg)
        toast.set_timeout(2)
        toast_overlay.add_toast(toast)

    # Header bar with ViewSwitcher + About button
    header = Adw.HeaderBar()
    stack = Adw.ViewStack()
    switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
    header.set_title_widget(switcher)

    about_btn = Gtk.Button(
        icon_name="help-about-symbolic",
        tooltip_text="О программе",
    )
    header.pack_end(about_btn)
    toolbar_view.add_top_bar(header)
    toolbar_view.set_content(stack)

    def open_about(*_):
        dlg = Adw.AboutDialog(
            application_name="Cajlatland Switcher",
            application_icon="cajlatland-switcher",
            developer_name="cajlat1kk",
            version=VERSION,
            comments=(
                "Локальное автопереключение раскладки (US ↔ ЙЦУКЕН) и осторожное "
                "исправление опечаток для Hyprland с полным словарём словоформ и n-граммами."
            ),
            website=REPO,
            issue_url=REPO + "/issues",
            license_type=Gtk.License.MIT_X11,
        )
        dlg.add_link("GitHub · @cajlat1kkk", "https://github.com/cajlat1kkk")
        dlg.add_link("Telegram · @IlyShalaev", "https://t.me/IlyShalaev")
        dlg.add_link("VK · ilyshalaev", "https://vk.ru/ilyshalaev")
        dlg.present(win)

    about_btn.connect("clicked", open_about)

    # ═══════════════════════════════════════════════════════════════════════
    # TAB 1: ОБЗОР
    # ═══════════════════════════════════════════════════════════════════════
    overview_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    overview_clamp = Adw.Clamp(
        maximum_size=640,
        margin_top=20,
        margin_bottom=24,
        margin_start=18,
        margin_end=18,
    )
    overview_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    overview_clamp.set_child(overview_box)
    overview_scroll.set_child(overview_clamp)

    # Hero status card
    hero_card = Gtk.Box(spacing=16, css_classes=["hero-card"])
    hero_icon = Gtk.Image(icon_name="cajlatland-switcher", pixel_size=52)
    hero_icon.set_valign(Gtk.Align.CENTER)
    hero_card.append(hero_icon)

    hero_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, hexpand=True)
    hero_text.set_valign(Gtk.Align.CENTER)
    title_row = Gtk.Box(spacing=10)
    title_row.append(Gtk.Label(label="Cajlatland Switcher", xalign=0, css_classes=["hero-title"]))
    status_pill = Gtk.Label(label="● Активен", css_classes=["status-pill"])
    status_pill.set_valign(Gtk.Align.CENTER)
    title_row.append(status_pill)
    hero_text.append(title_row)
    hero_sub = Gtk.Label(
        label="Универсальный ввод Hyprland · US ↔ RU · 1,6 млн словоформ",
        xalign=0,
        wrap=True,
        css_classes=["hero-sub"],
    )
    hero_text.append(hero_sub)
    hero_card.append(hero_text)

    hero_controls = Gtk.Box(spacing=10)
    hero_controls.set_valign(Gtk.Align.CENTER)
    pause_btn = Gtk.Button(label="Пауза", css_classes=["pill"])
    pause_btn.set_valign(Gtk.Align.CENTER)
    master_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
    master_switch.set_tooltip_text("Включить или остановить службу")
    hero_controls.append(pause_btn)
    hero_controls.append(master_switch)
    hero_card.append(hero_controls)
    overview_box.append(hero_card)

    syncing_state = [False]

    def on_master_toggled(widget, _pspec):
        if syncing_state[0]:
            return
        want = widget.get_active()
        values["enabled"] = want
        save_preferences(values)
        if not want and is_paused():
            try:
                pause_file().unlink()
            except OSError:
                pass
        subprocess.Popen(["systemctl", "--user", "restart" if want else "stop", UNIT])
        show_toast("Автопереключение включено" if want else "Служба остановлена")
        GLib.timeout_add(350, lambda: (refresh_status(), False)[1])

    def on_pause_clicked(*_):
        pf = pause_file()
        try:
            if pf.exists():
                pf.unlink()
                show_toast("Автопереключение возобновлено")
            else:
                pf.write_text("1")
                show_toast("Автопереключение на паузе")
        except OSError:
            show_toast("Не удалось изменить состояние паузы")
        refresh_status()

    master_switch.connect("notify::active", on_master_toggled)
    pause_btn.connect("clicked", on_pause_clicked)

    # Interactive playground card
    play_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["section-card"])
    play_header = Gtk.Box(spacing=8)
    play_title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
    play_title_box.append(Gtk.Label(label="Проверка ввода", xalign=0, css_classes=["heading"]))
    play_title_box.append(
        Gtk.Label(
            label="Введите слово в чужой раскладке и нажмите Пробел — или кликните пример ниже.",
            xalign=0,
            wrap=True,
            css_classes=["dim-label", "caption"],
        )
    )
    play_header.append(play_title_box)
    clear_btn = Gtk.Button(label="Очистить", css_classes=["flat"])
    clear_btn.set_valign(Gtk.Align.CENTER)
    play_header.append(clear_btn)
    play_card.append(play_header)

    field = Gtk.TextView(
        wrap_mode=Gtk.WrapMode.WORD_CHAR,
        left_margin=12,
        right_margin=12,
        top_margin=10,
        bottom_margin=10,
    )
    play_scroll = Gtk.ScrolledWindow(
        min_content_height=88,
        css_classes=["playground-box"],
    )
    play_scroll.set_child(field)
    play_card.append(play_scroll)

    preview_box = Gtk.Box(spacing=8, css_classes=["preview-banner"])
    preview_box.set_visible(False)
    preview_label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
    preview_box.append(Gtk.Image(icon_name="emblem-ok-symbolic"))
    preview_box.append(preview_label)
    play_card.append(preview_box)

    chips_flow = Gtk.FlowBox(
        selection_mode=Gtk.SelectionMode.NONE,
        column_spacing=6,
        row_spacing=6,
        max_children_per_line=8,
        homogeneous=False,
    )
    for sample in ("ghbdtn", "z yt pyf.", "xnj,s", "hf,jnf.", "gk.c", "руддщ цщкдв", "привте"):
        chip = Gtk.Button(label=sample, css_classes=["demo-chip"])

        def on_chip(_btn, text=sample):
            res = preview_engine(text)
            if res is not None:
                preview_label.set_markup(
                    f"<tt>{GLib.markup_escape_text(text)}</tt>  →  <b>{GLib.markup_escape_text(res)}</b>"
                )
                preview_box.set_visible(True)
            field.get_buffer().set_text(text)
            field.grab_focus()

        chip.connect("clicked", on_chip)
        chips_flow.append(chip)
    play_card.append(chips_flow)

    def on_clear(*_):
        field.get_buffer().set_text("")
        preview_box.set_visible(False)
        field.grab_focus()

    clear_btn.connect("clicked", on_clear)
    overview_box.append(play_card)

    # Gestures & Undo cheatsheet group
    gestures_group = Adw.PreferencesGroup(title="Управление и быстрая отмена")
    for title, subtitle, keys in (
        ("Сменить раскладку", "Короткое нажатие без удержания", ["Shift"]),
        ("Откат или перевод", "Отменяет замену, либо переводит слово / выделение", ["Shift ×2"]),
        ("Пауза автопереключения", "Временно отключает автоматическую замену", ["L Shift", "R Shift"]),
        ("Отмена + самообучение", "1-я отмена — на сессию, 2-я — навсегда в исключения", ["Esc", "Backspace ×2"]),
    ):
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        key_box = Gtk.Box(spacing=6)
        key_box.set_valign(Gtk.Align.CENTER)
        for k in keys:
            key_box.append(make_keycap(k))
        row.add_suffix(key_box)
        gestures_group.add(row)
    overview_box.append(gestures_group)

    p_overview = stack.add_titled(overview_scroll, "overview", "Обзор")
    p_overview.set_icon_name("input-keyboard-symbolic")

    # ═══════════════════════════════════════════════════════════════════════
    # TAB 2: НАСТРОЙКИ
    # ═══════════════════════════════════════════════════════════════════════
    settings_page = Adw.PreferencesPage()

    corr_group = Adw.PreferencesGroup(
        title="Автокоррекция",
        description="Локальная модель проверяет обе раскладки по завершению слова пробелом.",
    )
    gest_group = Adw.PreferencesGroup(
        title="Жесты Shift",
        description="Обычное удержание Shift для заглавных букв и сочетаний клавиш не меняется.",
    )

    def bind_switch(group, key, title, subtitle):
        row = Adw.SwitchRow(title=title, subtitle=subtitle, active=values[key])

        def on_changed(widget, _pspec):
            values[key] = widget.get_active()
            save_preferences(values)

        row.connect("notify::active", on_changed)
        group.add(row)
        return row

    bind_switch(
        corr_group,
        "layout",
        "Исправлять раскладку",
        "Автопереключение US ↔ ЙЦУКЕН со словоформами, n-граммами и откатом коротких слов",
    )
    bind_switch(
        corr_group,
        "typos",
        "Исправлять опечатки",
        "Осторожная коррекция очевидных опечаток без порчи падежей и сленга",
    )
    bind_switch(
        gest_group,
        "single",
        "Один Shift — смена раскладки",
        "Мгновенное переключение раскладки коротким нажатием",
    )
    bind_switch(
        gest_group,
        "double",
        "Двойной Shift — откат и перевод",
        "Отменяет автозамену или переводит последнее слово / выделенный текст",
    )
    bind_switch(
        gest_group,
        "chord",
        "Оба Shift — пауза автопереключения",
        "Одновременное нажатие левого и правого Shift",
    )

    learn_group = Adw.PreferencesGroup(
        title="Самообучение",
        description="Отменённые слова хранятся локально в виде HMAC-хешей (открытый текст не сохраняется).",
    )
    learn_row = Adw.ActionRow(title="Запомненные исключения")
    reset_learn_btn = Gtk.Button(
        label="Сбросить",
        css_classes=["destructive-action", "pill"],
        valign=Gtk.Align.CENTER,
    )
    learn_row.add_suffix(reset_learn_btn)
    learn_group.add(learn_row)

    def refresh_learned():
        perm, pend = learned_stats()
        if perm == 0 and pend == 0:
            learn_row.set_subtitle("Список пуст — отменённые слова появятся здесь автоматически")
            reset_learn_btn.set_sensitive(False)
        else:
            learn_row.set_subtitle(f"Постоянных слов: {perm}  ·  Наблюдается (1 отмена): {pend}")
            reset_learn_btn.set_sensitive(True)

    def on_reset_learned(*_):
        dlg = Adw.AlertDialog(
            heading="Сбросить обученные исключения?",
            body="Все слова, запомненные после отмен автопереключения, снова начнут проверяться движком.",
        )
        dlg.add_response("cancel", "Отмена")
        dlg.add_response("reset", "Сбросить")
        dlg.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("cancel")
        dlg.set_close_response("cancel")

        def on_resp(_d, response):
            if response == "reset":
                try:
                    clear_learned()
                    show_toast("Обученные исключения сброшены")
                except sqlite3.Error:
                    show_toast("Не удалось очистить базу обучения")
                refresh_learned()

        dlg.connect("response", on_resp)
        dlg.present(win)

    reset_learn_btn.connect("clicked", on_reset_learned)
    refresh_learned()

    settings_page.add(corr_group)
    settings_page.add(gest_group)
    settings_page.add(learn_group)

    p_settings = stack.add_titled(settings_page, "settings", "Настройки")
    p_settings.set_icon_name("emblem-system-symbolic")

    # ═══════════════════════════════════════════════════════════════════════
    # TAB 3: ИСКЛЮЧЕНИЯ
    # ═══════════════════════════════════════════════════════════════════════
    exc_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    exc_clamp = Adw.Clamp(
        maximum_size=640,
        margin_top=18,
        margin_bottom=24,
        margin_start=18,
        margin_end=18,
    )
    exc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    exc_clamp.set_child(exc_box)
    exc_scroll.set_child(exc_clamp)

    search_bar = Gtk.Box(spacing=10)
    search_entry = Gtk.SearchEntry(
        placeholder_text="Поиск приложения или ввод класса окна Hyprland…",
        hexpand=True,
    )
    exc_count_badge = Gtk.Label(label="Исключено: 0", css_classes=["count-badge"])
    exc_count_badge.set_valign(Gtk.Align.CENTER)
    search_bar.append(search_entry)
    search_bar.append(exc_count_badge)
    exc_box.append(search_bar)

    exc_hint = Gtk.Label(
        label="Включённый переключатель отключает автокоррекцию в приложении. Изменения применяются сразу.",
        xalign=0,
        wrap=True,
        css_classes=["dim-label", "caption"],
    )
    exc_box.append(exc_hint)

    apps_listbox = Gtk.ListBox(
        selection_mode=Gtk.SelectionMode.NONE,
        css_classes=["boxed-list"],
    )
    exc_box.append(apps_listbox)

    catalog = {}
    icons = {}
    running_classes = set()

    def populate_catalog():
        catalog.clear()
        icons.clear()
        running_classes.clear()
        for item in Gio.AppInfo.get_all():
            if item.get_nodisplay():
                continue
            ident = item.get_id()
            if not ident:
                continue
            wm = getattr(item, "get_startup_wm_class", lambda: None)()
            key = (wm or ident.removesuffix(".desktop")).casefold()
            catalog[key] = item.get_display_name()
            if item.get_icon():
                icons[key] = item.get_icon()
        catalog.update(excluded.DEFAULTS)
        try:
            clients = json.loads(subprocess.check_output(["hyprctl", "-j", "clients"], timeout=1))
            for w in clients:
                cls = w.get("class")
                if cls:
                    k = cls.casefold()
                    running_classes.add(k)
                    catalog.setdefault(k, cls)
        except (ValueError, OSError, subprocess.SubprocessError):
            pass

    def render_exceptions(*_):
        while child := apps_listbox.get_first_child():
            apps_listbox.remove(child)
        try:
            items = excluded.load()
        except (OSError, ValueError):
            show_toast("Не удалось прочитать список исключений")
            return
        enabled_set = {k.casefold() for k in items}
        exc_count_badge.set_text(f"Исключено: {len(enabled_set)}")

        names = {**{k.casefold(): k for k in items}, **catalog}
        term = search_entry.get_text().strip().casefold()
        matches = [
            (key, name)
            for key, name in names.items()
            if term in (key + " " + name).casefold()
        ]
        custom_add = term and not any(c.isspace() for c in term) and term not in names

        # Sort: excluded & running first, then alphabetical
        matches.sort(
            key=lambda pair: (
                0 if pair[0] in enabled_set else (1 if pair[0] in running_classes else 2),
                pair[1].casefold(),
            )
        )

        if custom_add:
            add_row = Adw.ActionRow(
                title=f"Добавить «{term}»",
                subtitle="Пользовательский класс окна Hyprland",
                activatable=True,
            )
            add_row.add_prefix(Gtk.Image(icon_name="list-add-symbolic", pixel_size=24))
            add_btn = Gtk.Button(label="Добавить", css_classes=["suggested-action", "pill"], valign=Gtk.Align.CENTER)

            def do_add(*_, val=term):
                try:
                    saved = [i for i in excluded.load() if i.casefold() != val]
                    saved.append(val)
                    excluded.store(saved)
                    show_toast(f"Добавлено в исключения: {val}")
                    search_entry.set_text("")
                    render_exceptions()
                except (OSError, ValueError):
                    show_toast("Не удалось сохранить исключение")

            add_btn.connect("clicked", do_add)
            add_row.connect("activated", do_add)
            add_row.add_suffix(add_btn)
            apps_listbox.append(add_row)

        for key, name in matches:
            locked = excluded.protected(key) or (
                key != "jetbrains-*"
                and key.startswith("jetbrains-")
                and "jetbrains-*" in enabled_set
            )
            row = Adw.ActionRow(title=name, subtitle=key)
            if key in icons:
                img = Gtk.Image.new_from_gicon(icons[key])
                img.set_pixel_size(28)
            else:
                img = Gtk.Image(
                    icon_name="security-high-symbolic" if locked else "application-x-executable-symbolic",
                    pixel_size=24,
                )
            row.add_prefix(img)

            if key in running_classes:
                row.add_suffix(
                    Gtk.Label(
                        label="Открыто",
                        css_classes=["app-running-badge"],
                        valign=Gtk.Align.CENTER,
                    )
                )
            if locked:
                lock_ico = Gtk.Image(
                    icon_name="changes-prevent-symbolic",
                    tooltip_text="Защищено системным правилом (терминал или менеджер паролей)",
                    valign=Gtk.Align.CENTER,
                )
                lock_ico.add_css_class("dim-label")
                row.add_suffix(lock_ico)

            sw = Gtk.Switch(
                active=locked or key in enabled_set,
                sensitive=not locked,
                valign=Gtk.Align.CENTER,
            )

            def on_toggle(widget, _pspec, val=key, disp=name):
                try:
                    saved = [i for i in excluded.load() if i.casefold() != val]
                    if widget.get_active():
                        saved.append(val)
                    excluded.store(saved)
                    exc_count_badge.set_text(f"Исключено: {len(saved)}")
                    if val == "jetbrains-*":
                        GLib.idle_add(render_exceptions)
                except (OSError, ValueError):
                    show_toast(f"Не удалось сохранить {disp}")
                    GLib.idle_add(render_exceptions)

            sw.connect("notify::active", on_toggle)
            row.add_suffix(sw)
            apps_listbox.append(row)

    search_entry.connect("search-changed", render_exceptions)

    def on_tab_changed(_stack, _pspec):
        name = stack.get_visible_child_name()
        if name == "exceptions":
            populate_catalog()
            render_exceptions()
        elif name == "settings":
            refresh_learned()

    stack.connect("notify::visible-child-name", on_tab_changed)

    p_exc = stack.add_titled(exc_scroll, "exceptions", "Исключения")
    p_exc.set_icon_name("application-x-executable-symbolic")

    # ═══════════════════════════════════════════════════════════════════════
    # LIVE STATUS REFRESH
    # ═══════════════════════════════════════════════════════════════════════
    def refresh_status():
        running = service_active()
        paused = running and is_paused()
        syncing_state[0] = True
        master_switch.set_active(running)
        syncing_state[0] = False

        for cls in ("state-on", "state-paused", "state-off"):
            hero_card.remove_css_class(cls)
            status_pill.remove_css_class(cls)

        if not running:
            hero_card.add_css_class("state-off")
            status_pill.add_css_class("state-off")
            status_pill.set_text("● Выключен")
            pause_btn.set_sensitive(False)
            pause_btn.set_label("Пауза")
        elif paused:
            hero_card.add_css_class("state-paused")
            status_pill.add_css_class("state-paused")
            status_pill.set_text("● На паузе")
            pause_btn.set_sensitive(True)
            pause_btn.set_label("Возобновить")
        else:
            hero_card.add_css_class("state-on")
            status_pill.add_css_class("state-on")
            status_pill.set_text("● Активен")
            pause_btn.set_sensitive(True)
            pause_btn.set_label("Пауза")
        return True

    refresh_status()
    timer = GLib.timeout_add_seconds(3, refresh_status)
    win.connect("close-request", lambda *_: (GLib.source_remove(timer), False)[1])
    win.present()


def main():
    app = Adw.Application(application_id="org.cajlatland.Switcher")
    app.connect("activate", build_window)
    app.run([])


if __name__ == "__main__":
    main()
