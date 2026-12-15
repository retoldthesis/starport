# Starport

A launcher for Starbound and OpenStarbound that works like Prism Launcher does for Minecraft. I got tired of juggling mod folders by hand, so I built this for myself and cleaned it up enough to share.

Works on Linux, Windows and macOS, but I only use it on Linux (see Status below).

## What it does
- Instances: every instance has its own mods, saves, logs and launch options. You can group them, rename them and give them a background and an icon.
- One shared mod library: each mod is stored once on disk. When you start the game the enabled mods get linked into the instance, and they are removed again when it closes.
- Mod browser: Steam Workshop (items and collections), Nexus Mods (needs your own API key), GitHub releases and direct .pak/.zip links. You can also drag mod files onto the window.
- Modpacks: export a .zip or share a code with a friend.
- Troubleshooting: dependency check before launch, conflict scanner, a bisect mode that finds the mod that crashes the game, and a log viewer.
- Save backups and a way to compare two instances.
- Dedicated server per instance (optional).
- Installs OpenStarbound for you (you still need your own copy of Starbound).

## Install
Everything is on the [releases page](https://github.com/retoldthesis/starport/releases/latest):

| System | File |
| --- | --- |
| Windows | Starport.exe |
| macOS | Starport.dmg (not signed, right click > Open the first time) |
| Fedora and friends | the .rpm |
| Debian / Ubuntu / Mint | the .deb |
| Arch / Manjaro | the .pkg.tar.zst (`sudo pacman -U ...`) |
| Any Linux | starport.flatpak, or starport-install.sh (installs to your home folder, run with `--remove` to undo) |

The Flatpak is sandboxed. Launching through Steam from inside it might not work on every setup, if that happens use one of the other packages.

## Run from source
```
pip install -r requirements.txt
python -m starport
```
Needs Python 3.10 or newer.

## Workshop downloads
Browsing the Workshop needs no login. To actually get the files you can either:
1. Use steamcmd (Settings > Install steamcmd). If anonymous login is refused, sign in once in a terminal with `steamcmd +login <your user>`.
2. Subscribe in the Steam client. Starport picks the files up from Steam's workshop folder, but Steam then loads those mods in every instance.

## Status
I develop and test this on Linux. The Windows and macOS builds come out of CI and I have not run them myself yet, so expect rough edges there. Bug reports are welcome.

## License
MIT
