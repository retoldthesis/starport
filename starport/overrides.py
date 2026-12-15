"""Config/asset overrides layered over mods: shared (all instances) + per-instance. Only real changes count."""
import hashlib, json, shutil
from pathlib import Path
from . import core, paklib, platform_ as pf

META_NAME = "zz_starport_overrides"
INDEX = ".index.json"

def shared_root() -> Path: return core.DATA / "library" / "shared_overrides"
def inst_root(i) -> Path: return i.dir / "overrides"
def root_for(i, shared: bool) -> Path: return shared_root() if shared else inst_root(i)

def sha(b: bytes) -> str: return hashlib.sha256(b).hexdigest()

def _load(root: Path) -> dict:
    try: return json.loads((root / INDEX).read_text())
    except Exception: return {}

def _save(root: Path, idx: dict):
    root.mkdir(parents=True, exist_ok=True); (root / INDEX).write_text(json.dumps(idx, indent=1))

def _target(root: Path, asset: str) -> Path:
    t = (root / asset.lstrip("/")).resolve()
    if root.resolve() not in t.parents: raise ValueError("bad asset path")
    return t

def _find_mod(i, label: str):
    return next((m for m in i.mods if m.title == label), None)

def customize(i, mod, asset: str, shared: bool = False) -> Path:
    """Copy one asset out of a mod so the user can edit it; remembers the original's hash."""
    pak = i.pak_for(mod)
    if not pak or not pak.exists(): raise FileNotFoundError("mod file not downloaded")
    data = paklib.read_asset(pak, asset); root = root_for(i, shared); dest = _target(root, asset)
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data)
        idx = _load(root); idx[asset] = {"mod": mod.title, "orig": sha(data), "ver": paklib.describe(pak).get("version", "")}; _save(root, idx)
    return dest

def add_custom(i, asset: str, src: Path | None, shared: bool = False) -> Path:
    """A user-made file (e.g. a .patch) at an asset path; src=None creates an empty file."""
    root = root_for(i, shared); dest = _target(root, asset); dest.parent.mkdir(parents=True, exist_ok=True)
    if src and dest.exists(): raise FileExistsError("A file already exists there — reset it first")
    if src: shutil.copy2(src, dest)
    elif not dest.exists(): dest.write_text("")
    idx = _load(root); idx[asset] = {"mod": "", "orig": None, "ver": ""}; _save(root, idx); return dest

def entries(i) -> list[dict]:
    """All overrides visible to an instance: {asset, shared, path, status, mod}. status: modified | unchanged | stale | custom"""
    out = []
    for shared in (True, False):
        root = root_for(i, shared); idx = _load(root)
        for asset, meta in idx.items():
            try: path = _target(root, asset)
            except ValueError: continue
            if not path.exists(): continue
            cur = sha(path.read_bytes()); orig = meta.get("orig")
            if orig is None: status = "custom"
            elif cur == orig: status = "unchanged"
            else:
                status = "modified"
                m = _find_mod(i, meta.get("mod", ""))
                if m:
                    pak = i.pak_for(m)
                    try:
                        if pak and pak.exists() and sha(paklib.read_asset(pak, asset)) != orig: status = "stale"   # mod changed upstream since you copied it
                    except Exception: pass
            out.append({"asset": asset, "shared": shared, "path": path, "status": status, "mod": meta.get("mod", "")})
    return out

def reset(i, asset: str, shared: bool):
    root = root_for(i, shared); idx = _load(root)
    try: _target(root, asset).unlink(missing_ok=True)
    except ValueError: pass
    idx.pop(asset, None); _save(root, idx)

def move_scope(i, asset: str, to_shared: bool):
    src_root, dst_root = root_for(i, not to_shared), root_for(i, to_shared)
    sidx = _load(src_root)
    if asset not in sidx: return
    s, d = _target(src_root, asset), _target(dst_root, asset)
    if d.exists(): raise FileExistsError("An override for this file already exists in the other scope — reset one of them first")
    d.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(s), str(d))
    didx = _load(dst_root); didx[asset] = sidx.pop(asset); _save(dst_root, didx); _save(src_root, sidx)

def prune_unchanged(i) -> int:
    n = 0
    for e in entries(i):
        if e["status"] == "unchanged": reset(i, e["asset"], e["shared"]); n += 1
    return n

def copy_modified(src, dst) -> int:
    """Instance copy: carry over only overrides that were actually changed (shared ones are shared anyway)."""
    n = 0
    sroot, droot = inst_root(src), inst_root(dst); sidx = _load(sroot); didx = _load(droot)
    for e in entries(src):
        if e["shared"] or e["status"] == "unchanged": continue
        t = _target(droot, e["asset"]); t.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(e["path"], t)
        didx[e["asset"]] = sidx[e["asset"]]; n += 1
    if n: _save(droot, didx)
    return n

def build_overlay(i, target: Path) -> int:
    """Shadow overlay mod folder for launch: shared overrides first, instance overrides win. Unchanged copies are skipped (they never mask anything); otherwise the instance copy wins over shared."""
    shutil.rmtree(target, ignore_errors=True)
    skip = {(e["shared"], e["asset"]) for e in entries(i) if e["status"] == "unchanged"}
    n = 0
    for shared in (True, False):
        root = root_for(i, shared)
        if not root.exists(): continue
        for f in root.rglob("*"):
            if not f.is_file() or f.name == INDEX: continue
            asset = "/" + f.relative_to(root).as_posix()
            if (shared, asset) in skip: continue
            d = target / f.relative_to(root); d.parent.mkdir(parents=True, exist_ok=True)
            if d.exists() or d.is_symlink(): d.unlink()
            pf.link_or_copy(f, d); n += 1
    if n: (target / "_metadata").write_text(json.dumps({"name": "starport_overrides", "friendlyName": "Starport overrides", "priority": 9999, "version": "1", "author": "starport"}))
    else: shutil.rmtree(target, ignore_errors=True)
    return n
