"""Starport core: instances, Workshop resolving, modpacks, launching."""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from . import platform_ as pf, paklib, share, overrides

APPID = "211820"
HOME = Path.home()
DATA = pf.data_home() / "starport"
INSTANCES = DATA / "instances"
CONFIG = DATA / "config.json"
API = "https://api.steampowered.com/ISteamRemoteStorage/"

def _cfg() -> dict:
    try: return json.loads(CONFIG.read_text())
    except Exception: return {}

def save_cfg(c: dict):
    DATA.mkdir(parents=True, exist_ok=True); CONFIG.write_text(json.dumps(c, indent=2))
    try: CONFIG.chmod(0o600)                       # may hold an API key
    except OSError: pass

def steam_roots() -> list[Path]:
    return pf.library_dirs()

def workshop_dirs() -> list[Path]:
    return [r / "steamapps/workshop/content" / APPID for r in steam_roots()]

def find_games() -> dict[str, Path]:
    """Detected game installs: key -> game root (contains assets/ and linux/)."""
    c = _cfg(); out = {}
    cands = {"starbound": [Path(c["starbound_path"])] if c.get("starbound_path") else [],
             "openstarbound": [Path(c["openstarbound_path"])] if c.get("openstarbound_path") else []}
    cands["starbound"] += [r / "steamapps/common/Starbound" for r in steam_roots()]
    cands["openstarbound"] += [DATA / "OpenStarbound", HOME / "Games/Starbound", HOME / "Games/OpenStarbound"]
    for k, lst in cands.items():
        for p in lst:
            if (p / "assets/packed.pak").exists() and pf.game_exe(p):
                if k == "starbound" and (p / "assets/opensb.pak").exists(): continue    # an OpenStarbound folder, not vanilla
                out[k] = p; break
    return out

GAME_NAMES = {"starbound": "Starbound (vanilla)", "openstarbound": "OpenStarbound"}

# ---------------------------------------------------------------- workshop
def parse_id(text: str) -> str | None:
    text = text.strip()
    if text.isdigit(): return text
    m = re.search(r"[?&]id=(\d+)", text)
    return m.group(1) if m else None

def _post(endpoint: str, data: dict) -> dict:
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(API + endpoint, body)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["response"]

def item_details(ids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(ids), 100):
        chunk = ids[i:i + 100]
        d = {"itemcount": len(chunk)}
        d.update({f"publishedfileids[{n}]": x for n, x in enumerate(chunk)})
        for it in _post("GetPublishedFileDetails/v1/", d).get("publishedfiledetails", []):
            if it.get("result") == 1: out[str(it["publishedfileid"])] = it
    return out

def parse_collection_page(html: str) -> list[str]:
    """Item ids listed on a Workshop collection page, in page order, without duplicates."""
    seen, out = set(), []
    for i in re.findall(r'id="sharedfile_(\d+)"[^>]*class="collectionItem"', html) + \
             re.findall(r'class="collectionItem"[^>]*id="sharedfile_(\d+)"', html):
        if i not in seen: seen.add(i); out.append(i)
    return out

def _collection_page_items(cid: str) -> list[str]:
    """Fallback for collections the Steam API refuses (it answers 'result 9' for some)."""
    req = urllib.request.Request(f"https://steamcommunity.com/sharedfiles/filedetails/?id={cid}",
                                 headers={"User-Agent": "Mozilla/5.0 (Starport)", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return parse_collection_page(r.read().decode("utf-8", "replace"))

def collection_items(cid: str) -> list[str]:
    try:
        r = _post("GetCollectionDetails/v1/", {"collectioncount": 1, "publishedfileids[0]": cid})
        det = (r.get("collectiondetails") or [{}])[0]
        if det.get("result") == 1:
            ids = [str(c["publishedfileid"]) for c in (det.get("children") or []) if c.get("filetype", 0) == 0]
            if ids: return ids
    except Exception: pass
    try: return _collection_page_items(cid)          # API said no: read the public page instead
    except urllib.error.HTTPError as e:
        if e.code == 429: raise RuntimeError("Steam is limiting requests right now. Wait a minute and try again.")
        return []
    except Exception: return []

def resolve_workshop(text: str) -> list[dict]:
    """Item or collection URL/id -> list of {id,title,updated}."""
    pid = parse_id(text)
    if not pid: raise ValueError("Not a Workshop link or id")
    ids = collection_items(pid) or [pid]
    det = item_details(ids)
    out = [{"id": i, "title": det[i]["title"], "updated": int(det[i].get("time_updated", 0))}
           for i in ids if i in det]
    if not out:
        raise RuntimeError(f"Steam returned nothing for {pid}: the item or collection may be private, removed, "
                           "or Steam is refusing the request. Try again in a minute.")
    return out

def workshop_pak(wid: str) -> Path | None:
    """Locate a downloaded workshop item's .pak (Steam's workshop folder or our steamcmd dir)."""
    if not safe_id(wid): return None
    dirs = workshop_dirs() + [DATA / "steamcmd-content/steamapps/workshop/content" / APPID]
    for d in dirs:
        p = d / wid
        if p.is_dir():
            for f in sorted(p.iterdir()):
                if f.suffix == ".pak": return f
            # old-style mods ship unpacked: the folder that holds .metadata is the mod
            for f in [p, *sorted(x for x in p.iterdir() if x.is_dir())]:
                if (f / ".metadata").is_file(): return f
    return None

def steamcmd_path() -> str | None:
    c = _cfg().get("steamcmd")
    for p in (c, shutil.which("steamcmd"), str(DATA / "steamcmd/steamcmd.sh"), str(DATA / "steamcmd/steamcmd.exe")):
        if p and Path(p).exists(): return p
    return None

def steamcmd_command(ids: list[str]) -> tuple[list[str], str]:
    exe = steamcmd_path()
    if not exe: raise RuntimeError("steamcmd not configured (Settings → Install steamcmd)")
    user = _cfg().get("steam_user") or "anonymous"
    args = [exe, "+force_install_dir", str(DATA / "steamcmd-content"), "+login", user]
    for i in ids: args += ["+workshop_download_item", APPID, i]
    return args + ["+quit"], user

def steamcmd_env(user: str) -> dict:
    """Anonymous downloads run with a private HOME so steamcmd never touches the real Steam client's folders.
    (With a Steam user set, steamcmd must use the normal HOME where its cached login lives.)"""
    env = dict(os.environ)
    if user == "anonymous" and not pf.WIN:
        h = DATA / "steamcmd-home"; h.mkdir(parents=True, exist_ok=True); env["HOME"] = str(h)
    return env

def steamcmd_analyze(out: str, ids: list[str], user: str) -> list[str]:
    """Return ids that failed; raise RuntimeError for login problems."""
    failed = [i for i in ids if not workshop_pak(i)]
    if failed and user != "anonymous" and re.search(r"password|Steam Guard|Login Failure|Two-factor", out, re.I):
        raise RuntimeError(f"steamcmd needs a cached login for '{user}': run steamcmd once in a terminal with +login {user} and sign in, then retry")
    if failed and user == "anonymous" and re.search(r"No subscription|Access Denied|Failure", out, re.I):
        raise RuntimeError("Anonymous download was refused for Starbound — set your Steam user in Settings (and sign in once in a terminal) or subscribe via Steam")
    return failed

def steamcmd_download(ids: list[str], log=print) -> list[str]:
    """Blocking, non-interactive Workshop download with steamcmd. Returns the ids that failed."""
    args, user = steamcmd_command(ids)
    try: p = subprocess.run(args, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL, env=steamcmd_env(user))
    except subprocess.TimeoutExpired: raise RuntimeError("steamcmd timed out (it may be waiting for a password / Steam Guard code)")
    out = (p.stdout or "") + (p.stderr or ""); log(out[-1500:])
    return steamcmd_analyze(out, ids, user)

def workshop_bytes(wid: str) -> int:
    """Bytes of a Workshop item currently on disk in the steamcmd content tree (partial or complete)."""
    if not safe_id(wid): return 0
    n = 0
    for sub in ("downloads", "content"):
        d = DATA / "steamcmd-content/steamapps/workshop" / sub / APPID / wid
        if d.is_dir():
            for f in d.rglob("*"):
                try:
                    if f.is_file(): n += f.stat().st_size
                except OSError: pass
    return n

def open_in_steam(wid: str):
    pf.open_url(f"steam://url/CommunityFilePage/{wid}")

# ---------------------------------------------------------------- shared mod library
def lib_dir() -> Path: return DATA / "library" / "mods"
def tmp_dir() -> Path:
    d = DATA / "tmp"; d.mkdir(parents=True, exist_ok=True); return d

def _hash_path(p: Path) -> str:
    h = hashlib.sha256()
    if p.is_dir():
        for f in sorted(x for x in p.rglob("*") if x.is_file() and not x.is_symlink()):
            h.update(f.relative_to(p).as_posix().encode())
            with open(f, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
    else:
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()

def lib_add(path: Path, move: bool = False) -> str:
    """Store a mod file/folder once in the shared library (deduped by content); returns its library name."""
    path = Path(path)
    if path.is_symlink(): raise ValueError("Symlinks can't be added — add the real file or folder")
    lib_dir().mkdir(parents=True, exist_ok=True)
    rp, lr = path.resolve(), lib_dir().resolve()
    if rp == lr or lr in rp.parents or rp in lr.parents: raise ValueError("That is the mod library itself")
    h = _hash_path(path)[:12]
    same = next((p for p in lib_dir().iterdir() if p.name.startswith(h + "-")), None)     # identical content already stored
    name = same.name if same else f"{h}-{safe_file(re.sub(r'^[0-9a-f]{8,16}-', '', path.name))}"
    dst = lib_dir() / name
    if not dst.exists():
        if path.is_dir(): shutil.copytree(path, dst, ignore=lambda d, names: [n for n in names if (Path(d) / n).is_symlink()])
        else: shutil.copy2(path, dst)
    if move and path.exists():
        shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
    return name

def library_items() -> list[dict]:
    """Everything in the shared library with details and which instances reference it."""
    used: dict[str, list[str]] = {}
    for inst in list_instances():
        for m in inst.mods:
            if m.source == "local" and m.file: used.setdefault(m.file, []).append(inst.name)
    out = []
    if lib_dir().exists():
        for p in sorted(lib_dir().iterdir(), key=lambda x: x.name.lower()):
            if p.name.startswith("."): continue
            try: size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size
            except OSError: size = 0
            info = {}
            try: info = paklib.describe(p)
            except Exception: pass
            out.append({"name": p.name, "path": p, "size": size, "info": info, "used_by": used.get(p.name, []), "dir": p.is_dir()})
    return out

def library_delete(name: str) -> list[str]:
    """Delete a mod from the library. Instances keep their entry (it just shows as missing). Returns affected instances."""
    p = (lib_dir() / safe_file(name))
    if p.parent.resolve() != lib_dir().resolve() or p.name in ("", ".", "..") or not (p.exists() or p.is_symlink()): raise ValueError("Not a library mod")
    users = [it["used_by"] for it in library_items() if it["name"] == p.name]
    shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    return users[0] if users else []

def local_path(i: "Instance", m: "Mod") -> Path | None:
    """Where a local mod lives: shared library first, then the legacy per-instance folder."""
    if not m.file: return None
    f = safe_file(m.file)
    for c in (lib_dir() / f, i.localdir / f):
        if c.exists(): return c
    return None

def migrate_local(i: "Instance"):
    """Move an instance's legacy modfiles/ into the shared library (dedupes identical files across instances)."""
    if not i.localdir.exists(): return
    changed = False
    for m in i.mods:
        if m.source != "local" or (lib_dir() / safe_file(m.file)).exists(): continue
        old = i.localdir / safe_file(m.file)
        if old.exists():
            m.file = lib_add(old, move=True); changed = True              # only files that belong to a mod are moved
    if changed: i.save()
    try: i.localdir.rmdir()                                               # only if now empty
    except OSError: pass

MANIFEST = ".starport-links.json"

# ---------------------------------------------------------------- instances
@dataclass
class Mod:
    title: str
    source: str = "workshop"       # workshop | local
    id: str = ""                   # workshop id
    file: str = ""                 # local pak filename (inside instance/modfiles)
    enabled: bool = True
    updated: int = 0


# Dependency names that mean the game itself, not a mod.
GAME_ASSETS = {"base", "core", "starbound", "opensb", "openstarbound"}


@dataclass
class Instance:
    name: str
    game: str = "openstarbound"
    mods: list[Mod] = field(default_factory=list)
    extra_args: str = ""
    group: str = ""
    icon: str = ""             # filename inside the instance dir
    background: str = ""       # filename inside the instance dir
    auto_backup: bool = False
    last_played: float = 0.0
    playtime: float = 0.0

    @property
    def dir(self) -> Path: return INSTANCES / safe(self.name)
    @property
    def modsdir(self) -> Path: return self.dir / "mods"
    @property
    def localdir(self) -> Path: return self.dir / "modfiles"
    @property
    def storage(self) -> Path: return self.dir / "storage"
    @property
    def server_storage(self) -> Path: return self.dir / "server-storage"       # the dedicated server keeps its own world/config

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "instance.json").write_text(json.dumps(asdict(self), indent=2))

    @staticmethod
    def load(d: Path) -> "Instance":
        j = json.loads((d / "instance.json").read_text())
        j["mods"] = [Mod(**m) for m in j.get("mods", [])]
        i = Instance(**j)
        i.name = d.name            # directory is the source of truth for the name
        return i

    def mod_state(self, m: Mod) -> str:
        if m.source == "local":
            return "ok" if local_path(self, m) else "missing"
        return "ok" if workshop_pak(m.id) else "not downloaded"

    OVERLAY = "zz_starport_overrides"

    def sync(self, progress=None):
        """Shadow-link every enabled mod from the shared library into this instance's mods dir."""
        self.modsdir.mkdir(parents=True, exist_ok=True)
        self._clear_links()
        used = set(); made = []; todo = [m for m in self.mods if m.enabled]
        for n, m in enumerate(todo):
            if progress: progress(n, len(todo), m.title)
            src = self.pak_for(m)
            if src and src.exists():
                name = (f"{m.id}.pak" if src.is_file() else m.id) if m.source == "workshop" else safe_file(m.file)
                if name in used: continue
                used.add(name)
                dst = self.modsdir / name
                if dst.exists() or dst.is_symlink(): continue          # a user's own file with that name: leave it alone
                pf.link_or_copy(src, dst); made.append(name)
        (self.modsdir / MANIFEST).write_text(json.dumps(sorted(made)))
        if progress: progress(len(todo), len(todo), "")

    def unsync(self):
        """Remove the temporary shadow copy (links + overrides overlay) after the game closed."""
        self._clear_links()
        shutil.rmtree(self.modsdir / self.OVERLAY, ignore_errors=True)

    def _clear_links(self):
        owned = set()
        try: owned |= set(json.loads((self.modsdir / MANIFEST).read_text()))
        except Exception: pass
        (self.modsdir / MANIFEST).unlink(missing_ok=True)
        pf.clear_dir_links(self.modsdir, owned)

    def write_bootconfig(self, game: Path, server: bool = False) -> Path:
        st = self.server_storage if server else self.storage
        st.mkdir(parents=True, exist_ok=True); logs = self.dir / ("server-logs" if server else "logs"); logs.mkdir(exist_ok=True)
        cfg = {"assetDirectories": [f"{game.as_posix()}/assets/", f"{self.modsdir.as_posix()}/"],
               "storageDirectory": f"{st.as_posix()}/", "logDirectory": f"{logs.as_posix()}/"}
        p = self.dir / ("sbinit-server.config" if server else "sbinit.config"); p.write_text(json.dumps(cfg, indent=2)); return p

    def prepare(self, progress=None, vanilla: bool = False, server: bool = False, reuse: bool = False) -> Path:
        """Everything that must happen before the game starts (safe to run in a thread). Returns the bootconfig."""
        game = find_games().get(self.game)
        if not game: raise RuntimeError(f"{GAME_NAMES.get(self.game, self.game)} not found (set its folder in Settings or install it)")
        if server:
            if not pf.server_exe(game): raise RuntimeError(f"No dedicated server found in {game} (vanilla Starbound ships starbound_server; OpenStarbound needs its server build)")
        elif not pf.game_exe(game): raise RuntimeError(f"No game executable found in {game}")
        migrate_local(self)
        if self.auto_backup and self.storage.exists():
            try: backup_saves(self)
            except Exception: pass
        if reuse: pass                                            # the instance's other process already has the shadow copy in place
        elif vanilla: self.modsdir.mkdir(parents=True, exist_ok=True); self.unsync()      # no mods, no overlay
        else:
            self.sync(progress)
            overrides.build_overlay(self, self.modsdir / self.OVERLAY)
        return self.write_bootconfig(game, server)

    def start_server(self, boot: Path) -> subprocess.Popen:
        exe = pf.server_exe(find_games()[self.game])
        with open(self.dir / "server-launcher.log", "w") as log:
            return subprocess.Popen([str(exe), "-bootconfig", str(boot)], cwd=exe.parent, env=pf.run_env(exe), stdout=log, stderr=subprocess.STDOUT)

    def server_config(self) -> Path: return self.server_storage / "starbound_server.config"

    def start(self, boot: Path) -> subprocess.Popen:
        exe = pf.game_exe(find_games()[self.game])
        self.last_played = time.time(); self.save()
        with open(self.dir / "launcher.log", "w") as log:
            return subprocess.Popen([str(exe), "-bootconfig", str(boot)] + self.extra_args.split(), cwd=exe.parent,
                                    env=pf.run_env(exe), stdout=log, stderr=subprocess.STDOUT)

    def launch(self) -> subprocess.Popen:
        return self.start(self.prepare())

    # ---- appearance
    def image_path(self, which: str) -> Path | None:
        f = getattr(self, which)
        return self.dir / f if f and (self.dir / f).exists() else None

    def set_image(self, which: str, src: Path | None):
        assert which in ("icon", "background")
        old = self.image_path(which)
        if src is None:
            if old: old.unlink(missing_ok=True)
            setattr(self, which, "")
        else:
            self.dir.mkdir(parents=True, exist_ok=True)
            name = f"{which}{Path(src).suffix.lower() or '.png'}"; dst = self.dir / name
            if Path(src).resolve() != dst.resolve(): shutil.copy2(src, dst)      # copy first, never lose the file
            if old and old.resolve() != dst.resolve(): old.unlink(missing_ok=True)
            setattr(self, which, name)
        self.save()

    def pak_for(self, m: Mod) -> Path | None:
        return workshop_pak(m.id) if m.source == "workshop" else local_path(self, m)

    def mod_info(self, m: Mod) -> dict:
        p = self.pak_for(m)
        return paklib.describe(p) if p and p.exists() else {}

    def dependency_issues(self) -> list[str]:
        """Preflight: `requires` entries of enabled mods that aren't provided by another enabled mod."""
        infos = {}
        for k, m in enumerate(self.mods):
            inf = self.mod_info(m)
            if inf: infos[k] = (m, inf)
        active = {inf.get("name") for (m, inf) in infos.values() if m.enabled}
        off = {inf.get("name"): m.title for (m, inf) in infos.values() if not m.enabled}
        out = []
        for (m, inf) in infos.values():
            if not m.enabled: continue
            for r in inf.get("requires") or []:
                r = str(r)
                if r in active or r.lower() in GAME_ASSETS: continue
                out.append(f"{m.title} needs “{r}”" + (f" — it is installed but disabled ({off[r]})" if r in off else " — not in this instance"))
        return out

    def conflicts(self) -> dict:
        paks = {m.title: self.pak_for(m) for m in self.mods if m.enabled}
        return paklib.conflicts({k: v for k, v in paks.items() if v and v.exists()})

def safe(n: str) -> str:
    s = re.sub(r"[^\w .-]", "_", n).strip().strip(".")
    if s.split(".")[0].upper() in ("CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))): s = "_" + s
    return s or "instance"

def safe_file(n: str) -> str:
    """A plain .pak filename with no path parts."""
    n = Path(str(n).replace("\\", "/")).name
    return n if n not in ("", ".", "..") else "mod.pak"

def safe_id(n: str) -> str:
    return n if str(n).isdigit() else ""

def mod_key(m: "Mod") -> str: return f"{m.source}:{m.id or m.file}"

def recover_bisect():
    """If the app died during a crash-bisect, put every instance's mod toggles back."""
    for inst in list_instances():
        b = inst.dir / "bisect-backup.json"
        if not b.exists(): continue
        try:
            orig = json.loads(b.read_text())
            for m in inst.mods: m.enabled = bool(orig.get(mod_key(m), m.enabled))
            inst.save()
        except Exception: continue
        b.unlink(missing_ok=True)

def list_instances() -> list[Instance]:
    out = []
    if INSTANCES.exists():
        for d in sorted(INSTANCES.iterdir()):
            try: out.append(Instance.load(d))
            except Exception: pass
    return out

def create_instance(name: str, game: str) -> Instance:
    i = Instance(name=safe(name), game=game)
    if i.dir.exists(): raise ValueError("An instance with that name exists")
    i.save(); return i

def delete_instance(i: Instance):
    d = i.dir.resolve()
    if d.parent != INSTANCES.resolve(): raise ValueError("Refusing to delete outside instances dir")
    shutil.rmtree(d, ignore_errors=True)

def copy_instance(i: Instance, new: str, with_saves: bool) -> Instance:
    n = Instance(name=safe(new), game=i.game, mods=[Mod(**asdict(m)) for m in i.mods], extra_args=i.extra_args, group=i.group)
    if n.dir.exists(): raise ValueError("An instance with that name exists")
    n.save()
    if i.localdir.exists(): shutil.copytree(i.localdir, n.localdir)     # legacy files only; new mods are shared
    overrides.copy_modified(i, n)                                      # only configs/assets the user actually changed
    if with_saves and i.storage.exists(): shutil.copytree(i.storage, n.storage)
    return n

def add_workshop(i: Instance, items: list[dict]) -> int:
    have = {m.id for m in i.mods if m.source == "workshop"}; n = 0
    for it in items:
        if it["id"] in have: continue
        i.mods.append(Mod(title=it["title"], id=it["id"], updated=it["updated"])); n += 1
    i.save(); return n

def add_local(i: Instance, path: Path, move: bool = False):
    """Add a .pak / unpacked folder / zip to the shared library and reference it from this instance."""
    path = Path(path)
    if path.is_file() and zipfile.is_zipfile(path) and path.suffix.lower() != ".pak":
        ex = tmp_dir() / f"unz-{uuid.uuid4().hex[:8]}"
        with zipfile.ZipFile(path) as z: _safe_extract(z, ex)
        try:
          paks = list(ex.rglob("*.pak"))
          if paks:
            for p in paks: add_local(i, p)
          else:
            roots = [m.parent for m in ex.rglob("_metadata")]
            if not roots: shutil.rmtree(ex, ignore_errors=True); raise ValueError("No mod found in that archive")
            r = min(roots, key=lambda x: len(x.parts))
            named = ex.parent / f"{ex.name}-d" / safe_file(r.name if r != ex else (path.stem or "mod"))
            named.parent.mkdir(parents=True); shutil.move(str(r), str(named))
            try: add_local(i, named)
            finally: shutil.rmtree(named.parent, ignore_errors=True)
        finally:
            shutil.rmtree(ex, ignore_errors=True)
        return
    name = lib_add(path, move=move)
    if not any(m.source == "local" and m.file == name for m in i.mods):
        i.mods.append(Mod(title=Path(path).stem if path.is_file() else path.name, source="local", file=name))
    i.save()

def _safe_extract(z: zipfile.ZipFile, dest: Path):
    dest.mkdir(parents=True, exist_ok=True); root = dest.resolve()
    for n in z.namelist():
        t = (dest / n).resolve()
        if root != t and root not in t.parents: raise ValueError("Unsafe path in archive")
    z.extractall(dest)

def check_updates(i: Instance) -> list[Mod]:
    ids = [m.id for m in i.mods if m.source == "workshop"]
    det = item_details(ids); out = []
    for m in i.mods:
        d = det.get(m.id)
        if d and int(d.get("time_updated", 0)) > m.updated:
            m.updated = int(d["time_updated"]); out.append(m)
    i.save(); return out

# ---------------------------------------------------------------- modpacks
def export_pack(i: Instance, dest: Path, bundle_workshop=False):
    man = {"format": 1, "name": i.name, "game": i.game, "extra_args": i.extra_args,
           "mods": [asdict(m) for m in i.mods]}
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("starport-pack.json", json.dumps(man, indent=2))
        for m in i.mods:
            lp = local_path(i, m) if m.source == "local" else None
            if lp and lp.is_dir():
                for f in lp.rglob("*"):
                    if f.is_file(): z.write(f, f"modfiles/{safe_file(m.file)}/{f.relative_to(lp).as_posix()}")
            elif lp:
                z.write(lp, f"modfiles/{safe_file(m.file)}")
            elif bundle_workshop and m.source == "workshop":
                p = workshop_pak(m.id)
                if p and p.is_dir():
                    for f in p.rglob("*"):
                        if f.is_file(): z.write(f, f"modfiles/{m.id}/{f.relative_to(p).as_posix()}")
                elif p: z.write(p, f"modfiles/{m.id}.pak")
        ov = overrides.entries(i)                                  # only configs the user really changed
        idx = {}
        for e in ov:
            if e["shared"] or e["status"] == "unchanged": continue
            z.write(e["path"], f"overrides{e['asset']}")
            idx[e["asset"]] = overrides._load(overrides.inst_root(i))[e["asset"]]
        if idx: z.writestr(f"overrides/{overrides.INDEX}", json.dumps(idx))

def import_pack(src: Path, name: str | None = None) -> Instance:
    with zipfile.ZipFile(src) as z:
        man = json.loads(z.read("starport-pack.json"))
        mods, seen = [], set()
        for m in man["mods"]:
            mm = Mod(**m); mm.id = safe_id(mm.id) if mm.source == "workshop" else ""
            mm.file = safe_file(mm.file) if mm.source == "local" else ""
            key = (mm.source, mm.id or mm.file)
            if key in seen or not key[1]: continue
            seen.add(key); mods.append(mm)
        game = man.get("game", "openstarbound")
        i = create_instance(name or str(man["name"]), game if game in GAME_NAMES else "openstarbound")
        i.extra_args = str(man.get("extra_args", ""))
        i.mods = mods
        ex = tmp_dir() / f"imp-{uuid.uuid4().hex[:8]}"
        try:
            _safe_extract(z, ex)
            mf = ex / "modfiles"; names = {}
            if mf.is_dir():
                for e in mf.iterdir(): names[e.name] = lib_add(e)          # into the shared library (deduped)
            for m in i.mods:
                if m.source == "local" and m.file in names: m.file = names[m.file]
                elif m.source == "workshop" and not workshop_pak(m.id) and (f"{m.id}.pak" in names or m.id in names):
                    m.source, m.file = "local", names.get(f"{m.id}.pak") or names[m.id]       # bundled workshop pak becomes a local mod
            ov = ex / "overrides"
            if ov.is_dir(): shutil.copytree(ov, overrides.inst_root(i), dirs_exist_ok=True)
        except Exception:
            delete_instance(i); raise
        finally:
            shutil.rmtree(ex, ignore_errors=True)
    i.save(); return i


# ---------------------------------------------------------------- groups (instances carry .group; empty groups live in config)
def all_groups() -> list[str]:
    g = set(_cfg().get("groups", [])) | {i.group for i in list_instances() if i.group}
    return sorted(g, key=str.lower)

def add_group(name: str):
    name = name.strip()
    if not name: return
    c = _cfg(); c["groups"] = sorted(set(c.get("groups", [])) | {name}); save_cfg(c)

def rename_group(old: str, new: str):
    new = new.strip()
    if not new or new == old: return
    for i in list_instances():
        if i.group == old: i.group = new; i.save()
    c = _cfg(); c["groups"] = sorted((set(c.get("groups", [])) - {old}) | {new})
    c["collapsed_groups"] = [new if x == old else x for x in c.get("collapsed_groups", [])]; save_cfg(c)

def delete_group(name: str):
    for i in list_instances():
        if i.group == name: i.group = ""; i.save()
    c = _cfg(); c["groups"] = [g for g in c.get("groups", []) if g != name]; save_cfg(c)

def set_group(i: Instance, group: str):
    i.group = group.strip(); i.save()
    if i.group: add_group(i.group)

# ---------------------------------------------------------------- rename
def rename_instance(i: Instance, new: str) -> Instance:
    new = safe(new)
    if new == i.name: return i
    dest = INSTANCES / new
    if dest.exists() and not os.path.samefile(dest, i.dir):
        raise ValueError("An instance with that name exists")
    if dest.exists():                                       # same directory under another case (case-insensitive filesystem)
        tmp = INSTANCES / (new + ".rename-tmp"); shutil.move(str(i.dir), str(tmp)); shutil.move(str(tmp), str(dest))
    else:
        shutil.move(str(i.dir), str(dest))
    i.name = new; i.save(); return i

# ---------------------------------------------------------------- saves & logs
MODSET = ".starport-mods.json"     # mod list stored inside every backup

def backups_dir(i: Instance) -> Path: return i.dir / "backups"

def backup_saves(i: Instance, keep: int = 10) -> Path:
    """Zip the instance's storage (characters, universe) into backups/."""
    d = backups_dir(i); d.mkdir(exist_ok=True)
    base = time.strftime("saves-%Y%m%d-%H%M%S"); dest = d / (base + ".zip"); n = 1
    while dest.exists(): dest = d / f"{base}-{n}.zip"; n += 1
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for f in i.storage.rglob("*"):
            if f.is_file(): z.write(f, f.relative_to(i.storage))
        z.writestr(MODSET, json.dumps([{"key": m.id or m.file, "title": m.title, "source": m.source} for m in i.mods if m.enabled]))
    olds = sorted(d.glob("saves-*.zip"))
    for o in olds[:-keep]: o.unlink(missing_ok=True)
    return dest

def list_backups(i: Instance) -> list[Path]:
    d = backups_dir(i); return sorted(d.glob("saves-*.zip"), reverse=True) if d.exists() else []

def restore_backup(i: Instance, zpath: Path):
    """Replace storage with the backup (current storage is backed up first)."""
    if not zpath.exists(): raise FileNotFoundError(zpath)
    if i.storage.exists(): backup_saves(i, keep=10_000)     # never prune the backup we are restoring from
    tmp = i.dir / ".restore"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir()
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            t = (tmp / n).resolve()
            if n != MODSET and tmp.resolve() in t.parents: z.extract(n, tmp)
    shutil.rmtree(i.storage, ignore_errors=True); shutil.move(str(tmp), str(i.storage))

def backup_mod_diff(i: Instance, zpath: Path) -> dict | None:
    """Compare the mods a backup was made with against the instance's current enabled mods (None for old backups)."""
    try:
        with zipfile.ZipFile(zpath) as z: then = json.loads(z.read(MODSET))
    except (KeyError, OSError, ValueError, zipfile.BadZipFile): return None
    now = {m.id or m.file: m.title for m in i.mods if m.enabled}; was = {m["key"]: m["title"] for m in then}
    return {"missing_now": [t for k, t in was.items() if k not in now], "new_since": [t for k, t in now.items() if k not in was]}

def compare_instances(a: Instance, b: Instance) -> dict:
    ka = {m.id or m.file: m for m in a.mods}; kb = {m.id or m.file: m for m in b.mods}
    return {"only_a": [m for k, m in ka.items() if k not in kb], "only_b": [m for k, m in kb.items() if k not in ka]}

def blame_log(i: Instance) -> dict:
    """Map asset paths mentioned in [Error]/[Warn] log lines to the mods that provide them."""
    from collections import Counter
    text = read_log(i, 100_000); files = {}
    for m in i.mods:
        p = i.pak_for(m)
        if m.enabled and p and p.exists():
            try: files[m.title] = set(paklib.read(p)["files"])
            except Exception: pass
    by_mod: Counter = Counter(); unknown: Counter = Counter(); samples = {}
    for ln in text.splitlines():
        if "[Error]" not in ln and "[Warn]" not in ln and "Exception" not in ln: continue
        for a in set(re.findall(r"'(/[\w./ -]+?\.\w+)'", ln)):
            hit = [t for t, fs in files.items() if a in fs]
            if hit:
                for t in hit: by_mod[t] += 1; samples.setdefault(t, a)
            else: unknown[a] += 1
    return {"mods": by_mod.most_common(), "samples": samples, "unknown": unknown.most_common(15)}

SERVER_DEFAULTS = json.loads('{"allowAdminCommands": true, "allowAdminCommandsFromAnyone": false, "allowAnonymousConnections": true, "allowAssetsMismatch": true, "anonymousConnectionsAreAdmin": false, "bannedIPs": [], "bannedUuids": [], "checkAssetsDigest": false, "clearPlayerFiles": false, "clearUniverseFiles": false, "clientIPJoinable": false, "clientP2PJoinable": true, "configurationVersion": {"basic": 2, "server": 4}, "crafting": {"filterHaveMaterials": false}, "gameServerBind": "::", "gameServerPort": 21025, "interactiveHighlight": true, "inventory": {"pickupToActionBar": true}, "maxPlayers": 8, "maxTeamSize": 4, "monochromeLighting": false, "playerBackupFileCount": 3, "queryServerBind": "::", "queryServerPort": 21025, "rconServerBind": "::", "rconServerPassword": "", "rconServerPort": 21026, "rconServerTimeout": 1000, "runQueryServer": false, "runRconServer": false, "safeScripts": true, "scriptInstructionLimit": 10000000, "scriptInstructionMeasureInterval": 10000, "scriptProfilingEnabled": false, "scriptRecursionLimit": 100, "serverFidelity": "automatic", "serverName": "A Starbound Server", "serverOverrideAssetsDigest": null, "serverUsers": {}, "tutorialMessages": true}')     # vanilla defaults as the game writes them (a partial file crashes the server)

def read_server_log(i: Instance, lines: int = 400) -> str:
    for p in (i.dir / "server-logs/starbound_server.log", i.server_storage / "starbound_server.log", i.dir / "server-launcher.log"):
        if p.exists(): return "".join(p.read_text(errors="replace").splitlines(True)[-lines:])
    return "(no server log yet — start the server once)"

def save_server_config(i: Instance, text: str) -> Path:
    """Validate JSON, keep a .bak of the previous file, then write (a stray comma makes Starbound discard the whole file)."""
    if not isinstance(json.loads(text, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(f"{c} is not valid JSON"))), dict): raise ValueError("The config must be a JSON object { … }")
    p = i.server_config(); p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists(): shutil.copy2(p, p.with_name(p.name + ".bak"))
    p.write_text(text); return p

def server_port(i: Instance) -> int:
    try: return int(json.loads(i.server_config().read_text()).get("gameServerPort", 21025))
    except Exception: return 21025

def port_open(port: int, host: str = "127.0.0.1", timeout: float = 1.0) -> bool:
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout): return True
    except (OSError, OverflowError): return False

def read_log(i: Instance, lines: int = 400) -> str:
    for p in (i.dir / "logs/starbound.log", i.storage / "starbound.log", i.dir / "launcher.log"):
        if p.exists():
            return "".join(p.read_text(errors="replace").splitlines(True)[-lines:])
    return "(no log yet — launch the game once)"

# ---------------------------------------------------------------- codes
def import_code(code: str, name: str | None = None) -> Instance:
    d = share.decode(share.resolve(code))
    game = d.get("g", "openstarbound"); base = safe(name or str(d.get("n", "Imported pack")))
    nm, k = base, 2
    while (INSTANCES / nm).exists(): nm = f"{base} {k}"; k += 1
    i = create_instance(nm, game if game in GAME_NAMES else "openstarbound"); i.extra_args = str(d.get("a", ""))
    seen = set()
    for mid, title, en in d["m"]:
        mid = safe_id(str(mid))
        if mid and mid not in seen: seen.add(mid); i.mods.append(Mod(title=str(title), id=mid, enabled=bool(en)))
    i.save(); return i
