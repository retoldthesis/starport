#!/bin/sh
# Builds dist/starport_<version>_all.deb (run from the repo root, needs dpkg-deb)
set -e
VER=$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
ROOT=build/deb/starport_${VER}_all
rm -rf "$ROOT"; mkdir -p "$ROOT/DEBIAN" "$ROOT/usr/lib/starport" dist
cp -r starport "$ROOT/usr/lib/starport/"
find "$ROOT" -name __pycache__ -prune -exec rm -rf {} +
install -Dm755 packaging/starport-launcher.sh "$ROOT/usr/bin/starport"
install -Dm644 packaging/starport.desktop "$ROOT/usr/share/applications/starport.desktop"
install -Dm644 packaging/starport.png "$ROOT/usr/share/icons/hicolor/256x256/apps/starport.png"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: starport
Version: $VER
Section: games
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets, python3-pyside6.qtnetwork
Maintainer: retoldthesis <174584043+retoldthesis@users.noreply.github.com>
Homepage: https://github.com/retoldthesis/starport
Description: Mod launcher for Starbound and OpenStarbound
 Instances with their own mods, saves and launch options, a shared mod
 library, Steam Workshop / Nexus Mods / GitHub browsing, modpack sharing
 and crash bisecting.
EOF
dpkg-deb --build --root-owner-group "$ROOT" "dist/starport_${VER}_all.deb"
