"""OS abstraction: data dirs, Steam/game discovery, launching, opening paths, linking."""
import os, re, shutil, subprocess, sys
from pathlib import Path

WIN = sys.platform.startswith("win")
MAC = sys.platform == "darwin"
LINUX = not (WIN or MAC)
HOME = Path.home()

def data_home() -> Path:
    if WIN: return Path(os.environ.get("APPDATA") or HOME / "AppData/Roaming")
    if MAC: return HOME / "Library/Application Support"
    return Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share")

def steam_roots() -> list[Path]:
    c = []
    if WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                c.append(Path(winreg.QueryValueEx(k, "SteamPath")[0]))
        except Exception: pass
        for env in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(env): c.append(Path(os.environ[env]) / "Steam")
    elif MAC:
        c.append(HOME / "Library/Application Support/Steam")
    else:
        c += [HOME / ".local/share/Steam", HOME / ".steam/steam", HOME / ".var/app/com.valvesoftware.Steam/.local/share/Steam"]
    seen, out = set(), []
    for p in c:
        try: r = p.resolve()
        except OSError: continue
        if r.exists() and r not in seen: seen.add(r); out.append(r)
    return out

def library_dirs() -> list[Path]:
    """All Steam library folders (root + extra libraries from libraryfolders.vdf)."""
    out = []
    for r in steam_roots():
        if r not in out: out.append(r)
        vdf = r / "steamapps/libraryfolders.vdf"
        try: txt = vdf.read_text(errors="ignore")
        except OSError: continue
        for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
            p = Path(m.group(1).replace("\\\\", "\\"))
            if p.exists() and p not in out: out.append(p)
    return out

_EXE_DIRS = ["linux", "osx", "mac", "win", "win64", "win32", "."]
_EXE_NAMES = ["starbound.exe", "starbound", "Starbound"] if not WIN else ["starbound.exe"]

def game_exe(root: Path) -> Path | None:
    """Find the client executable inside a Starbound / OpenStarbound folder."""
    want = [n for n in (["starbound.exe"] if WIN else ["starbound", "Starbound"])]
    for d in _EXE_DIRS:
        for n in want:
            p = root / d / n
            if p.is_file(): return p
    for pat in ("*/*/*/*/starbound*", "*/*/*/starbound*", "*/*/starbound*"):  # mac app bundles: osx/X.app/Contents/MacOS/starbound
        for p in root.glob(pat):
            if p.is_file() and p.name.lower() in ("starbound", "starbound.exe"): return p
    return None

def server_exe(root: Path) -> Path | None:
    """The dedicated-server binary next to the client (vanilla ships it; OpenStarbound only if its server build is installed)."""
    n = "starbound_server.exe" if WIN else "starbound_server"
    for d in _EXE_DIRS:
        p = root / d / n
        if p.is_file(): return p
    return None

def run_env(exe: Path) -> dict:
    env = dict(os.environ)
    d = str(exe.parent)
    if LINUX: env["LD_LIBRARY_PATH"] = d + ":./:" + env.get("LD_LIBRARY_PATH", "")
    elif MAC: env["DYLD_LIBRARY_PATH"] = d + ":" + env.get("DYLD_LIBRARY_PATH", "")
    return env

def open_path(p) -> None:
    p = str(p)
    if WIN: os.startfile(p)                                    # noqa
    elif MAC: subprocess.Popen(["open", p])
    else: subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def open_url(u: str) -> None:
    if WIN: os.startfile(u)                                    # noqa
    elif MAC: subprocess.Popen(["open", u])
    else: subprocess.Popen(["xdg-open", u], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def link_or_copy(src: Path, dst: Path) -> None:
    """Symlink if possible (not on Windows without privileges), else hardlink, else copy."""
    try: dst.symlink_to(src); return
    except (OSError, NotImplementedError): pass
    try: os.link(src, dst); return
    except OSError: pass
    shutil.copy2(src, dst)

def clear_dir_links(d: Path, owned=()) -> None:
    """Remove symlinks and the files we created ourselves (names in `owned`); never touch other real files."""
    if not d.is_dir(): return
    for f in d.iterdir():
        if f.is_symlink() or f.name in owned:
            try: f.unlink()
            except OSError:
                try: shutil.rmtree(f)                # copied folder mod
                except OSError: pass                 # locked by a running game (Windows)


def register_nxm(cmd: list[str]) -> str:
    """Make `cmd <url>` the handler for nxm:// links (Nexus 'Mod Manager download'). Returns a status text."""
    if WIN:
        import winreg
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\nxm")
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Nexus Mods Protocol"); winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        c = winreg.CreateKey(k, r"shell\open\command"); winreg.SetValueEx(c, "", 0, winreg.REG_SZ, " ".join(f'"{x}"' for x in cmd) + ' "%1"')
        return "Registered for this Windows user."
    if MAC: return "Automatic registration isn't supported on macOS — use the manual download instead."
    d = data_home() / "applications"; d.mkdir(parents=True, exist_ok=True)
    (d / "starport-nxm.desktop").write_text("[Desktop Entry]\nType=Application\nName=Starport (Nexus links)\nNoDisplay=true\nTerminal=false\n"
        "Exec=" + " ".join('"' + c.replace("\\", "\\\\").replace('"', '\\"') + '"' for c in cmd) + " %u\nMimeType=x-scheme-handler/nxm;\n")
    r = subprocess.run(["xdg-mime", "default", "starport-nxm.desktop", "x-scheme-handler/nxm"], check=False, timeout=15, capture_output=True)
    if r.returncode: raise RuntimeError("xdg-mime failed: " + (r.stderr.decode(errors="ignore").strip()[:200] or str(r.returncode)))
    return "Registered — Nexus's “Slow download / Mod Manager Download” buttons now open Starport."
