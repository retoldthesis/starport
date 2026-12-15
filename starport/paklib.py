"""Reader for Starbound SBAsset6 (.pak) archives: metadata + file index (no extraction needed)."""
import json, struct
from pathlib import Path

_cache: dict = {}

def _vlq(f):
    n = 0
    while True:
        b = f.read(1)
        if not b: raise EOFError
        n = (n << 7) | (b[0] & 0x7f)
        if not b[0] & 0x80: return n

def _vint(f):
    n = _vlq(f); return -((n + 1) >> 1) if n & 1 else n >> 1

def _str(f): return f.read(_vlq(f)).decode("utf-8", "replace")

def _variant(f):
    t = f.read(1)[0]
    if t == 1: return None
    if t == 2: return struct.unpack(">d", f.read(8))[0]
    if t == 3: return bool(f.read(1)[0])
    if t == 4: return _vint(f)
    if t == 5: return _str(f)
    if t == 6: return [_variant(f) for _ in range(_vlq(f))]
    if t == 7: return {_str(f): _variant(f) for _ in range(_vlq(f))}
    raise ValueError(f"bad variant type {t}")

def _read_dir(p: Path) -> dict:
    """Unpacked mod folder (has _metadata or .metadata): files map to (0, size)."""
    meta = {}
    for n in ("_metadata", ".metadata"):                           # the game accepts either name
        try: meta = json.loads((p / n).read_text(errors="replace")); break
        except Exception: pass
    files = {}
    for f in p.rglob("*"):
        if f.is_file(): files["/" + f.relative_to(p).as_posix()] = (0, f.stat().st_size)
    return {"meta": meta, "files": files}

def read_asset(path, asset: str) -> bytes:
    """Bytes of one asset inside a .pak (or unpacked mod folder)."""
    p = Path(path)
    if p.is_dir():
        t = (p / asset.lstrip("/")).resolve()
        if p.resolve() not in t.parents: raise ValueError("bad asset path")
        return t.read_bytes()
    off, ln = read(p)["files"][asset]
    with open(p, "rb") as f: f.seek(off); return f.read(ln)

def read(path) -> dict:
    """-> {'meta': {...}, 'files': {path: (offset, length)}}; raises on non-pak."""
    p = Path(path)
    if p.is_dir(): return _read_dir(p)
    st = p.stat(); key = (str(p), st.st_mtime_ns, st.st_size)
    if key in _cache: return _cache[key]
    with open(p, "rb") as f:
        if f.read(8) != b"SBAsset6": raise ValueError("not an SBAsset6 file")
        f.seek(struct.unpack(">Q", f.read(8))[0])
        if f.read(5) != b"INDEX": raise ValueError("bad index")
        meta = {_str(f): _variant(f) for _ in range(_vlq(f))}
        files = {}
        for _ in range(_vlq(f)):
            name = _str(f); off, ln = struct.unpack(">QQ", f.read(16)); files[name] = (off, ln)
        if not meta and "/_metadata" in files:                       # older mods keep it as a file
            off, ln = files["/_metadata"]; f.seek(off)
            try: meta = json.loads(f.read(ln).decode("utf-8", "replace"))
            except Exception: meta = {}
    info = {"meta": meta, "files": files}
    _cache[key] = info; return info

def describe(path) -> dict:
    """Friendly info for UI: name, friendly name, author, version, priority, requires."""
    try: m = read(path)["meta"]
    except Exception: return {}
    return {"name": m.get("name", ""), "title": m.get("friendlyName") or m.get("name", ""), "author": m.get("author", ""),
            "version": str(m.get("version", "")), "priority": m.get("priority", 0), "requires": m.get("requires", []),
            "includes": m.get("includes", []), "description": m.get("description", "")}

def conflicts(paks: dict) -> dict:
    """paks: label -> path. Returns {'overrides': {asset: [labels]}, 'dupes': {internal name: [labels]}}.
    Patches (.patch) stack by design and are ignored; _metadata is ignored."""
    seen, names = {}, {}
    for label, path in paks.items():
        try: info = read(path)
        except Exception: continue
        n = info["meta"].get("name")
        if n: names.setdefault(n, []).append(label)
        for f in info["files"]:
            if f.endswith(".patch") or f == "/_metadata": continue
            seen.setdefault(f, []).append(label)
    return {"overrides": {a: l for a, l in seen.items() if len(l) > 1}, "dupes": {n: l for n, l in names.items() if len(l) > 1}}
