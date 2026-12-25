#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
(( EUID != 0 )) || { echo 'Запустите установщик от обычного пользователя.' >&2; exit 1; }
if [[ ${1:-} != --no-packages ]]; then
    sudo pacman -S --needed rust gcc pkgconf at-spi2-core json-c sqlite wayland glib2 gtk4 libadwaita python-gobject ibus hunspell-ru hunspell-en_us xorg-xwayland libxkbcommon lua wl-clipboard
fi
cfg="${XDG_CONFIG_HOME:-$HOME/.config}"
app="$HOME/.local/share/cajlatland-switcher"
build="${XDG_CACHE_HOME:-$HOME/.cache}/cajlatland-switcher/build"
mkdir -p "$app"
cp -R Cargo.toml Cargo.lock build.rs LICENSE README.md README.ru.md src dictionaries tests ./*.py build-method input-method.xml virtual-keyboard.xml hyprland-lock-notify.xml lua-bridge.c method.c selection.c ibus-native.c runtime.c runtime.h switcher.ini "$app/"
cargo build --release --locked --offline --manifest-path "$app/Cargo.toml" --target-dir "$build"
bash "$app/build-method" "$build/wayland"
install -Dm755 integration/cajlatland-switcher "$HOME/.local/bin/cajlatland-switcher"
for unit in integration/*.service; do install -Dm644 "$unit" "$cfg/systemd/user/${unit##*/}"; done
install -Dm644 integration/switcher-shift.lua "$cfg/hypr/modules/switcher-shift.lua"
install -Dm644 integration/cajlatland-switcher.desktop "$HOME/.local/share/applications/cajlatland-switcher.desktop"
install -Dm644 integration/cajlatland-switcher.svg "$HOME/.local/share/icons/hicolor/scalable/apps/cajlatland-switcher.svg"
systemctl --user daemon-reload
# Universal daemon now handles all Wayland/XWayland/Electron/Firefox/GTK/Qt apps directly.
# Stop legacy IBus adapter so it never double-processes IBus clients.
systemctl --user stop cajlatland-switcher-ibus.service 2>/dev/null || true
if command -v ibus >/dev/null 2>&1 && [[ $(ibus engine 2>/dev/null || true) == cajlatland-switcher ]]; then
    ibus engine xkb:us::eng 2>/dev/null || true
fi
if [[ -n ${WAYLAND_DISPLAY:-} && -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
    systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE
    systemctl --user restart cajlatland-switcher.service
    hyprctl reload >/dev/null 2>&1 || true
fi
echo 'Установлено. Подключите модуль Hyprland по инструкции в README.'
