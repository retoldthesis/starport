"""Mod sources (Steam Workshop browse, GitHub, direct URL) + OpenStarbound installer. Stdlib only."""
import io, json, lzma, platform, re, shutil, tarfile, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path
from . import platform_ as pf

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0"
APPID = "211820"

def http_get(url: str, timeout=30, headers=None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()

def download(url: str, dest: Path, progress=None, timeout=60) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0); got = 0
        while chunk := r.read(1 << 20):
            f.write(chunk); got += len(chunk)
            if progress: progress(got, total)
    return dest

# ------------------------------------------------------------ Steam Workshop (no API key needed)
SORTS = {"Trending": "trend", "Most popular": "totaluniquesubscribers", "Newest": "mostrecent", "Recently updated": "lastupdated"}

def _unesc(s: str) -> str:
    try: return json.loads('"' + s + '"')
    except Exception: return s

def steam_browse(query="", sort="trend", page=1, collections=False) -> list[dict]:
    q = {"appid": APPID, "browsesort": "textsearch" if query else sort, "section": "collections" if collections else "readytouseitems", "p": page, "numperpage": 30}
    if query: q["searchtext"] = query
    html = http_get("https://steamcommunity.com/workshop/browse/?" + urllib.parse.urlencode(q)).decode("utf-8", "replace")
    out, seen = [], set()
    for chunk in html.split('publishedfileid\\":\\"')[1:]:
        m = re.match(r"(\d+)\\\"", chunk)
        if not m or m.group(1) in seen: continue
        def f(name, num=False):
            r = re.search(r'\\"%s\\":%s' % (name, r"(\d+)" if num else r'\\"(.*?)(?<!\\)\\"'), chunk[:6000])
            return r.group(1) if r else ""
        title = _unesc(f("title"))
        if not title: continue
        seen.add(m.group(1))
        out.append({"id": m.group(1), "title": title, "desc": _unesc(f("short_description")), "preview": _unesc(f("preview_url")),
                    "subs": int(f("subscriptions", True) or 0), "updated": int(f("time_updated", True) or 0), "type": "collection" if collections else "item"})
    return out

# ------------------------------------------------------------ GitHub
def github_search(query: str) -> list[dict]:
    q = urllib.parse.quote(f"{query} starbound in:name,description,topics fork:false")
    d = json.loads(http_get(f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=25", headers={"Accept": "application/vnd.github+json"}))
    return [{"repo": r["full_name"], "title": r["name"], "desc": r.get("description") or "", "stars": r["stargazers_count"], "url": r["html_url"]} for r in d.get("items", [])]

def github_pak_assets(repo: str) -> list[dict]:
    d = json.loads(http_get(f"https://api.github.com/repos/{repo}/releases/latest", headers={"Accept": "application/vnd.github+json"}))
    return [{"name": a["name"], "url": a["browser_download_url"], "size": a["size"]} for a in d.get("assets", []) if a["name"].lower().endswith((".pak", ".zip"))]

# ------------------------------------------------------------ Nexus Mods (personal API key)
NEXUS = "https://api.nexusmods.com/v1"
NEXUS_GAME = "starbound"

class NexusError(Exception): pass
class NexusNeedsWebsite(NexusError): pass     # free account: the download must be started on nexusmods.com

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None          # never forward the API key to another host

def _nexus(key: str, path: str):
    if not key: raise NexusError("Add your Nexus API key in Settings first.")
    req = urllib.request.Request(NEXUS + path, headers={"User-Agent": UA, "apikey": key, "Application-Name": "Starport",
                                                         "Application-Version": "0.3", "Accept": "application/json"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 401: raise NexusError("Nexus rejected the API key (check it in Settings).")
        if e.code == 403 and "download_link" in path:
            raise NexusNeedsWebsite("Nexus only gives free accounts download links via the website — use “Open page”, download manually, then add the file with “＋ .pak file”, or paste an nxm:// link into Direct URL.")
        if e.code == 403: raise NexusError("Nexus refused the request (403).")
        if e.code == 429: raise NexusError("Nexus rate limit reached, try again later.")
        raise NexusError(f"Nexus error {e.code}")
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise NexusError(f"Couldn't reach Nexus: {e}")

def nexus_search(key: str, query: str = "") -> list[dict]:
    """The v1 API has no text search: merge trending / latest / updated lists and filter them locally."""
    seen, out = set(), []
    for lst in ("trending", "latest_updated", "latest_added"):
        for m in _nexus(key, f"/games/{NEXUS_GAME}/mods/{lst}.json"):
            if m["mod_id"] in seen: continue
            seen.add(m["mod_id"])
            if query and query.lower() not in (m.get("name", "") + " " + m.get("summary", "")).lower(): continue
            out.append({"nexus_id": m["mod_id"], "title": m.get("name") or f"Mod {m['mod_id']}", "desc": m.get("summary") or "",
                        "stars": m.get("endorsement_count", 0), "preview": m.get("picture_url") or "", "updated": m.get("updated_timestamp", 0),
                        "url": f"https://www.nexusmods.com/{NEXUS_GAME}/mods/{m['mod_id']}"})
    return out

def nexus_files(key: str, mod_id) -> list[dict]:
    fs = _nexus(key, f"/games/{NEXUS_GAME}/mods/{int(mod_id)}/files.json").get("files", [])
    fs = [f for f in fs if f.get("category_name") in ("MAIN", "UPDATE", "OPTIONAL", None)]
    fs.sort(key=lambda f: (f.get("category_name") != "MAIN", -f.get("uploaded_timestamp", 0)))
    return [{"id": f["file_id"], "name": f.get("name") or f.get("file_name", ""), "file_name": f.get("file_name", ""), "version": f.get("version", "")} for f in fs]

def nexus_link(key: str, mod_id, file_id, nxm_key: str = "", expires: str = "") -> str:
    q = f"?key={urllib.parse.quote(nxm_key)}&expires={urllib.parse.quote(expires)}" if nxm_key else ""
    links = _nexus(key, f"/games/{NEXUS_GAME}/mods/{int(mod_id)}/files/{int(file_id)}/download_link.json{q}")
    if not links: raise NexusError("Nexus returned no download link.")
    return links[0]["URI"]

def parse_nxm(url: str):
    """nxm://starbound/mods/123/files/456?key=..&expires=.. -> (mod, file, key, expires) or None."""
    u = urllib.parse.urlparse(url)
    if u.scheme != "nxm": return None
    parts = u.path.strip("/").split("/"); qs = urllib.parse.parse_qs(u.query)
    try: return int(parts[1]), int(parts[3]), qs.get("key", [""])[0], qs.get("expires", [""])[0]
    except (IndexError, ValueError): return None

def fetch_paks(url: str, dest_dir: Path) -> list[Path]:
    """Download a .pak (or a .zip containing .paks) into dest_dir; returns the pak paths."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = Path(urllib.parse.urlparse(url).path).name or "mod.pak"
    tmp = dest_dir / ("." + name + ".part")
    try:
        download(url, tmp)
        if name.lower().endswith(".zip") or zipfile.is_zipfile(tmp):
            out = []
            with zipfile.ZipFile(tmp) as z:
                for n in z.namelist():
                    if n.lower().endswith(".pak") and not n.endswith("/"):
                        t = dest_dir / Path(n).name; t.write_bytes(z.read(n)); out.append(t)
            if not out:
                with zipfile.ZipFile(tmp) as z: has_meta = any(Path(n).name == "_metadata" for n in z.namelist())
                if not has_meta: raise ValueError("No .pak file or unpacked mod inside that archive")
                target = dest_dir / (Path(name).stem + ".zip"); shutil.move(tmp, target); return [target]   # core.add_local unpacks it
            return out
        target = dest_dir / (name if name.lower().endswith(".pak") else name + ".pak"); shutil.move(tmp, target)
        return [target]
    finally:
        if tmp.exists(): tmp.unlink()

# ------------------------------------------------------------ OpenStarbound installer
def _asset_name() -> str:
    m = platform.machine().lower()
    if pf.WIN: return "OpenStarbound-Windows-Client.zip"
    if pf.MAC: return "OpenStarbound-macOS-Silicon-Client.tar.lz" if m in ("arm64", "aarch64") else "OpenStarbound-macOS-Intel-Client.tar.lz"
    return "OpenStarbound-Linux-ARM-Clang-Client.tar.lz" if m in ("aarch64", "arm64") else "OpenStarbound-Linux-Clang-Client.tar.lz"

class LzipReader(io.RawIOBase):
    """Streaming lzip (.lz) decompressor (multi-member aware) built on the stdlib lzma raw decoder."""
    def __init__(self, f): self.f = f; self.inbuf = b""; self.buf = b""; self.dec = None; self.done = False
    def readable(self): return True
    def _take(self, n):
        while len(self.inbuf) < n:
            more = self.f.read(1 << 20)
            if not more: break
            self.inbuf += more
        out, self.inbuf = self.inbuf[:n], self.inbuf[n:]; return out
    def _next(self):
        if self.dec is None:
            hdr = self._take(6)
            if len(hdr) < 6: self.done = True; return
            if hdr[:4] != b"LZIP": raise ValueError("not an lzip stream")
            ds = 1 << (hdr[5] & 0x1f); ds -= (ds // 16) * (hdr[5] >> 5)
            self.dec = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA1, "dict_size": ds, "lc": 3, "lp": 0, "pb": 2}])
        if self.dec.eof:
            self.inbuf = self.dec.unused_data + self.inbuf; self.dec = None; self._take(20)    # member trailer
            return
        data = self._take(1 << 20)
        if not data: self.done = True; return
        self.buf += self.dec.decompress(data)
    def readinto(self, b):
        while len(self.buf) < len(b) and not self.done: self._next()
        n = min(len(b), len(self.buf)); b[:n] = self.buf[:n]; self.buf = self.buf[n:]; return n

def _extract_tar_lz(archive: Path, dest: Path):
    with open(archive, "rb") as raw, tarfile.open(fileobj=io.BufferedReader(LzipReader(raw), 1 << 20), mode="r|") as t:
        for m in t:
            target = (dest / m.name).resolve()
            if dest.resolve() not in target.parents and target != dest.resolve(): continue   # path traversal guard
            if m.issym() or m.islnk():
                continue
            t.extract(m, dest, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))

def install_openstarbound(target: Path, vanilla_root: Path | None, progress=None, log=print) -> Path:
    """Download the latest OpenStarbound client for this OS into target and add the base assets from vanilla."""
    if vanilla_root is None or not (vanilla_root / "assets/packed.pak").exists():
        raise RuntimeError("Starbound (vanilla) install not found — OpenStarbound needs its packed.pak")
    rel = json.loads(http_get("https://api.github.com/repos/OpenStarbound/OpenStarbound/releases/latest", headers={"Accept": "application/vnd.github+json"}))
    want = _asset_name(); a = next((x for x in rel["assets"] if x["name"] == want), None)
    if not a: raise RuntimeError(f"No release asset '{want}'")
    log(f"Downloading OpenStarbound {rel['tag_name']} ({a['size'] // 1048576} MB)…")
    tmp = target.parent / ".osb-download"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True, exist_ok=True)
    try:
        arc = download(a["browser_download_url"], tmp / want, progress)
        log("Extracting…"); ex = tmp / "x"; ex.mkdir()
        if want.endswith(".zip"):
            with zipfile.ZipFile(arc) as z:
                for n in z.namelist():
                    t = (ex / n).resolve()
                    if ex.resolve() in t.parents: z.extract(n, ex)
        else: _extract_tar_lz(arc, ex)
        top = next((p for p in ex.iterdir() if p.is_dir() and len(list(ex.iterdir())) == 1), ex)   # strip client_distribution/
        target.mkdir(parents=True, exist_ok=True)
        shutil.copytree(top, target, dirs_exist_ok=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    (target / "assets").mkdir(exist_ok=True); shutil.copy2(vanilla_root / "assets/packed.pak", target / "assets/packed.pak")
    exe = pf.game_exe(target)
    if exe and not pf.WIN: exe.chmod(exe.stat().st_mode | 0o111)
    if not exe: raise RuntimeError("Installed, but couldn't find the game executable in " + str(target))
    log(f"OpenStarbound {rel['tag_name']} installed → {target}"); return target


def install_steamcmd(dest: Path) -> Path:
    """Download Valve's official steamcmd into dest (user-initiated)."""
    url = ("https://steamcdn-a.akamaihd.net/client/installer/steamcmd.zip" if pf.WIN else
           "https://steamcdn-a.akamaihd.net/client/installer/steamcmd_osx.tar.gz" if pf.MAC else
           "https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz")
    dest.mkdir(parents=True, exist_ok=True); arc = download(url, dest / url.rsplit("/", 1)[1])
    try:
        if arc.suffix == ".zip":
            with zipfile.ZipFile(arc) as z: z.extractall(dest)
        else:
            with tarfile.open(arc) as t: t.extractall(dest, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    finally: arc.unlink(missing_ok=True)
    exe = dest / ("steamcmd.exe" if pf.WIN else "steamcmd.sh")
    if not exe.exists(): raise RuntimeError("steamcmd not found after extraction")
    if not pf.WIN: exe.chmod(exe.stat().st_mode | 0o111)
    return exe
