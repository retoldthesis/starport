"""Modpack codes. Long code = self-contained (works offline). Short code = optional upload to a paste service."""
import base64, json, re, urllib.parse, urllib.request, zlib

PREFIX = "SFP1."
SHORT = "SFS1."
PASTE_API = "https://dpaste.com/api/v2/"

def encode(inst) -> str:
    """Workshop mods + settings only (local .pak files can't be shared by code)."""
    d = {"n": inst.name, "g": inst.game, "a": inst.extra_args,
         "m": [[m.id, m.title, int(m.enabled)] for m in inst.mods if m.source == "workshop"],
         "l": [m.title for m in inst.mods if m.source == "local"]}
    raw = zlib.compress(json.dumps(d, separators=(",", ":"), ensure_ascii=False).encode(), 9)
    return PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")

def decode(code: str) -> dict:
    code = re.sub(r"\s+", "", code)
    if not code.startswith(PREFIX): raise ValueError("Not a Starport long code")
    b = code[len(PREFIX):]; b += "=" * (-len(b) % 4)
    z = zlib.decompressobj(); raw = z.decompress(base64.urlsafe_b64decode(b), 4 << 20)   # hard 4 MB output cap
    if z.unconsumed_tail or not z.eof: raise ValueError("Code too large or corrupt")
    d = json.loads(raw)
    if not isinstance(d, dict) or "m" not in d: raise ValueError("Corrupt code")
    return d

def upload(code: str, days: int = 30) -> str:
    """Upload a long code to dpaste.com; returns a short code. Sends ONLY the pack code."""
    body = urllib.parse.urlencode({"content": code, "syntax": "text", "expiry_days": days}).encode()
    req = urllib.request.Request(PASTE_API, body, {"User-Agent": "Starport"})
    with urllib.request.urlopen(req, timeout=20) as r: url = r.read().decode().strip()
    m = re.search(r"dpaste\.com/([A-Za-z0-9]+)", url)
    if not m: raise RuntimeError("Unexpected response from paste service")
    return SHORT + m.group(1)

def resolve(code: str) -> str:
    """Short or long code -> long code."""
    code = code.strip()
    if code.startswith(SHORT):
        pid = code[len(SHORT):]
        if not re.fullmatch(r"[A-Za-z0-9]{3,16}", pid): raise ValueError("Bad short code")
        req = urllib.request.Request(f"https://dpaste.com/{pid}.txt", headers={"User-Agent": "Starport"})
        with urllib.request.urlopen(req, timeout=20) as r: return r.read(8 << 20).decode().strip()
    return code
