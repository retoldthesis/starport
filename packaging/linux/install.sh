#!/bin/sh
# Installs Starport for the current user (no root needed).
# Usage: ./install.sh            install / update
#        ./install.sh --remove   uninstall (your instances and mods are kept)
set -e
APP="${XDG_DATA_HOME:-$HOME/.local/share}/starport-app"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"

if [ "$1" = "--remove" ]; then
    rm -rf "$APP" "$BIN/starport" "$APPS/starport.desktop" "$ICONS/starport.png"
    echo "Starport removed. Your data in ~/.local/share/starport was left alone."
    exit 0
fi

command -v python3 >/dev/null || { echo "python3 is required"; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Python 3.10 or newer is required"; exit 1; }

rm -rf "$APP"; mkdir -p "$APP" "$BIN" "$APPS" "$ICONS"
python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install --quiet --upgrade pip
"$APP/venv/bin/pip" install --quiet "$SRC"

cat > "$BIN/starport" <<EOF
#!/bin/sh
exec "$APP/venv/bin/python" -m starport "\$@"
EOF
chmod +x "$BIN/starport"
cp "$SRC/packaging/starport.png" "$ICONS/starport.png"
sed "s|^Exec=.*|Exec=$BIN/starport %U|" "$SRC/packaging/starport.desktop" > "$APPS/starport.desktop"
update-desktop-database "$APPS" >/dev/null 2>&1 || true
echo "Starport installed. Start it from your app menu or run: starport"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Note: $BIN is not in your PATH." ;; esac
