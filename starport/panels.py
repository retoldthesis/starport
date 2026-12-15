"""Workspace panels: Browse, Conflicts, Settings, Saves & Logs + Share/Import-code dialogs."""
import json, time
import uuid
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QComboBox, QFrame,
    QPlainTextEdit, QListWidget, QCheckBox, QFileDialog, QMessageBox, QInputDialog, QDialog, QApplication, QFormLayout, QProgressBar)
from . import core, sources, share, gui, overrides
from .gui import bg, bus

def mk(text, obj="ghost", fn=None):
    b = QPushButton(text); b.setObjectName(obj); b.setCursor(Qt.PointingHandCursor)
    if fn: b.clicked.connect(lambda _=False: fn())
    return b

def fmt_n(n):
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.0f}k" if n >= 1e4 else str(n)

# ================================================================= Browse
class ResultCard(QFrame):
    def __init__(self, data, on_add, on_open, kind):
        super().__init__(); self.setObjectName("row"); self.d = data
        l = QHBoxLayout(self); l.setContentsMargins(12, 10, 12, 10); l.setSpacing(14)
        self.thumb = QLabel(); self.thumb.setFixedSize(128, 72); self.thumb.setAlignment(Qt.AlignCenter); self.thumb.setStyleSheet(f"background:{gui.PANEL};border-radius:{gui.R-4}px"); l.addWidget(self.thumb)
        c = QVBoxLayout(); c.setSpacing(2)
        t = QLabel(data["title"]); t.setStyleSheet("font-weight:800;font-size:14px"); t.setWordWrap(True); c.addWidget(t)
        d = QLabel((data.get("desc") or "")[:220]); d.setObjectName("muted"); d.setWordWrap(True); d.setMaximumHeight(44); c.addWidget(d)
        meta = (f"{fmt_n(data['subs'])} subscribers" if "subs" in data else f"★ {data.get('stars', 0)}") + (f"  ·  updated {time.strftime('%Y-%m-%d', time.localtime(data['updated']))}" if data.get("updated") else "")
        m = QLabel(meta); m.setStyleSheet(f"color:{gui.ACCENT};font-size:11px;font-weight:700"); c.addWidget(m); l.addLayout(c, 1)
        r = QVBoxLayout(); self.add = mk("＋ Add all" if kind == "collection" else "＋ Add", "primary", lambda: on_add(self)); r.addWidget(self.add)
        r.addWidget(mk("Open page", "ghost", lambda: on_open(data))); l.addLayout(r)
    def done(self, text="Added ✓"): self.add.setText(text); self.add.setEnabled(False)

class BrowserPanel(QWidget):
    SOURCES = ["Steam Workshop", "Steam Collections", "GitHub", "Nexus Mods", "Direct URL"]
    def __init__(self, inst, on_added):
        super().__init__(); self.inst = inst; self.on_added = on_added; self.page = 1; self.last = None; self.cache = {}
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        bar = QHBoxLayout(); bar.setSpacing(8)
        self.src = QComboBox(); self.src.addItems(self.SOURCES); self.src.currentIndexChanged.connect(self.src_changed); bar.addWidget(self.src)
        self.q = QLineEdit(); self.q.setPlaceholderText("Search mods…"); self.q.returnPressed.connect(self.search); bar.addWidget(self.q, 1)
        self.sort = QComboBox(); self.sort.addItems(list(sources.SORTS)); self.sort.currentIndexChanged.connect(self.search); bar.addWidget(self.sort)
        bar.addWidget(mk("Search", "primary", self.search)); v.addLayout(bar)
        self.status = QLabel("Browse Steam Workshop mods and collections, GitHub releases, or paste a direct .pak/.zip URL."); self.status.setObjectName("muted"); self.status.setWordWrap(True); v.addWidget(self.status)
        self.res = QVBoxLayout(); self.res.setSpacing(8); v.addLayout(self.res)
        self.more = mk("Load more", "ghost", self.load_more); self.more.hide(); v.addWidget(self.more)
        self._loaded = False
    def showEvent(self, e):
        super().showEvent(e)
        if not self._loaded: self._loaded = True; self.search()
    def src_changed(self):
        k = self.src.currentIndex(); self.sort.setVisible(k < 2); self.q.setPlaceholderText("https://…/mod.pak, nxm:// link, or a Workshop link" if k == 4 else "Search mods…")
        self.search()
    def search(self, *_):
        self.page = 1; self.gen = getattr(self, "gen", 0) + 1; gui.clear(self.res); self.more.hide(); self.fetch()
    def load_more(self): self.page += 1; self.fetch()
    def fetch(self):
        k = self.src.currentIndex(); q = self.q.text().strip(); self.status.setText("Loading…"); page = self.page; gen = getattr(self, "gen", 0)
        if k == 4:
            if not q: self.status.setText("Paste a direct link to a .pak / .zip, or a Steam Workshop link."); return
            self.status.setText("Downloading…")
            def run():
                if "steamcommunity.com" in q or q.isdigit(): return ("ws", core.resolve_workshop(q))
                nx = sources.parse_nxm(q)
                if nx: q2 = sources.nexus_link(core._cfg().get("nexus_key", ""), *nx)
                else: q2 = q
                return ("paks", sources.fetch_paks(q2, core.tmp_dir() / uuid.uuid4().hex[:8]))
            def done(r):
                if isinstance(r, Exception): self.status.setText(f"Failed: {r}"); return
                if r[0] == "ws": n = core.add_workshop(self.inst, r[1]); self.status.setText(f"Added {n} Workshop mod(s).")
                else:
                    for p in r[1]: core.add_local(self.inst, p, move=True)
                    self.status.setText(f"Installed {len(r[1])} file(s) from URL.")
                self.on_added()
            bg(run, done); return
        def run():
            if k == 2: return sources.github_search(q or "mod")
            if k == 3: return sources.nexus_search(core._cfg().get("nexus_key", ""), q)
            return sources.steam_browse(q, sources.SORTS[self.sort.currentText()], page, collections=(k == 1))
        def done(r):
            if gen != getattr(self, "gen", 0): return                 # a newer search superseded this one
            if isinstance(r, Exception): self.status.setText(f"Couldn't load results: {r}"); return
            self.status.setText(f"{len(r)} results" + (" (page %d)" % page if page > 1 else "") if r else "No results.")
            for d in r:
                card = ResultCard(d, self.add_item, self.open_page, "collection" if k == 1 else "item"); card.kind = k; self.res.addWidget(card)
                if d.get("preview"): self.thumb(card, d["preview"])
            self.more.setVisible(k < 2 and len(r) >= 30)
        bg(run, done)
    def thumb(self, card, url):
        def run():
            if url not in self.cache: self.cache[url] = sources.http_get(url, timeout=15)
            return self.cache[url]
        def done(b):
            if isinstance(b, Exception): return
            pm = QPixmap(); pm.loadFromData(b)
            if not pm.isNull(): card.thumb.setPixmap(pm.scaled(128, 72, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        bg(run, done)
    def open_page(self, d):
        core.pf.open_url(f"https://steamcommunity.com/sharedfiles/filedetails/?id={d['id']}" if "id" in d else d["url"])
    def add_item(self, card):
        d = card.d; k = card.kind; card.add.setEnabled(False); card.add.setText("Adding…")
        if k < 2:
            def done(r):
                if isinstance(r, Exception): card.add.setEnabled(True); card.add.setText("＋ Add"); self.status.setText(f"Failed: {r}"); return
                n = core.add_workshop(self.inst, r); card.done(f"Added {n} ✓"); self.on_added()
            bg(lambda: core.resolve_workshop(d["id"]), done)
        elif k == 3:
            key = core._cfg().get("nexus_key", "")
            def reset(msg=""):
                card.add.setEnabled(True); card.add.setText("＋ Add")
                if msg: self.status.setText(msg)
            def files(fs):
                if isinstance(fs, Exception) or not fs: return reset(str(fs) if isinstance(fs, Exception) else "No files on that Nexus page.")
                pick = fs[0]
                if len(fs) > 1:
                    names = [f"{f['name']} {f['version']}".strip() for f in fs]; n, ok = QInputDialog.getItem(self, "Which file?", "Files:", names, 0, False)
                    if not ok: return reset()
                    pick = fs[names.index(n)]
                def fin(r):
                    if isinstance(r, Exception):
                        if isinstance(r, sources.NexusNeedsWebsite):
                            core.pf.open_url(d["url"] + "?tab=files")
                            return reset("Opened the Nexus files page — click “Slow download” (or “Mod Manager Download”). If you enabled Nexus links in Settings, Starport adds it automatically; otherwise drop the downloaded file onto this window.")
                        return reset(f"Failed: {r}")
                    for p in r: core.add_local(self.inst, p, move=True)
                    card.done("Installed ✓"); self.on_added()
                def run():
                    url = sources.nexus_link(key, d["nexus_id"], pick["id"])
                    return sources.fetch_paks(url, core.tmp_dir() / uuid.uuid4().hex[:8])
                bg(run, fin)
            bg(lambda: sources.nexus_files(key, d["nexus_id"]), files)
        else:
            def assets():
                a = sources.github_pak_assets(d["repo"])
                return a
            def got(a):
                if isinstance(a, Exception) or not a:
                    card.add.setEnabled(True); card.add.setText("＋ Add"); self.status.setText("No downloadable .pak/.zip in the latest release." if not isinstance(a, Exception) else f"Failed: {a}"); return
                pick = a[0]
                if len(a) > 1:
                    names = [x["name"] for x in a]; n, ok = QInputDialog.getItem(self, "Which file?", "Release assets:", names, 0, False)
                    if not ok: card.add.setEnabled(True); card.add.setText("＋ Add"); return
                    pick = a[names.index(n)]
                def fin(r):
                    if isinstance(r, Exception): card.add.setEnabled(True); card.add.setText("＋ Add"); self.status.setText(f"Failed: {r}"); return
                    for p in r: core.add_local(self.inst, p, move=True)
                    card.done("Installed ✓"); self.on_added()
                bg(lambda: sources.fetch_paks(pick["url"], core.tmp_dir() / uuid.uuid4().hex[:8]), fin)
            bg(assets, got)

# ================================================================= Conflicts
class ConflictsPanel(QWidget):
    def __init__(self, inst):
        super().__init__(); self.inst = inst; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        top = QHBoxLayout(); top.addWidget(mk("⟳ Scan enabled mods", "primary", self.scan)); top.addWidget(mk("⇄ Compare with another instance…", "ghost", self.compare)); top.addStretch(); v.addLayout(top)
        self.out = QPlainTextEdit(); self.out.setReadOnly(True); self.out.setMinimumHeight(300); self.out.setFont(QFont("monospace", 10))
        self.out.setPlainText("Scans the enabled mods for assets that more than one mod provides (the later/higher-priority one wins), and for duplicate internal mod names (which the game rejects). .patch files stack by design and are ignored."); v.addWidget(self.out)
    def compare(self):
        others = [x.name for x in core.list_instances() if x.name != self.inst.name]
        if not others: self.out.setPlainText("No other instance to compare with."); return
        n, ok = QInputDialog.getItem(self, "Compare", "Compare with:", others, 0, False)
        if not ok: return
        o = core.Instance.load(core.INSTANCES / core.safe(n)); d = core.compare_instances(self.inst, o)
        L = [f"Only in {self.inst.name} ({len(d['only_a'])}):"] + [f"   {m.title}" for m in d["only_a"]] + ["", f"Only in {o.name} ({len(d['only_b'])}):"] + [f"   {m.title}" for m in d["only_b"]]
        self.out.setPlainText("\n".join(L))
        if d["only_b"] and QMessageBox.question(self, "Copy", f"Copy the {len(d['only_b'])} mod(s) that only {o.name} has into {self.inst.name}?") == QMessageBox.Yes:
            import copy
            for m in d["only_b"]: self.inst.mods.append(copy.copy(m))
            self.inst.save(); self.out.appendPlainText("\nCopied. (Shared files are reused — nothing is downloaded twice; Workshop mods may still need “Download missing”.)")
    def scan(self):
        self.out.setPlainText("Scanning…")
        def done(c):
            if isinstance(c, Exception): self.out.setPlainText(f"Scan failed: {c}"); return
            lines = []; ov = c["overrides"]
            if c["dupes"]:
                lines.append("⚠ DUPLICATE MOD NAMES (the game will refuse to load duplicates):")
                for n, l in c["dupes"].items(): lines.append(f"   {n}: {', '.join(l)}")
                lines.append("")
            if ov:
                groups = {}
                for asset, labels in ov.items(): groups.setdefault(tuple(sorted(labels)), []).append(asset)
                lines.append(f"{len(ov)} overlapping assets between {len(groups)} mod combination(s):")
                for labels, assets in sorted(groups.items(), key=lambda x: -len(x[1])):
                    lines.append(f"\n▸ {' ↔ '.join(labels)}   ({len(assets)} assets)")
                    for a in sorted(assets)[:8]: lines.append(f"     {a}")
                    if len(assets) > 8: lines.append(f"     … and {len(assets) - 8} more")
            dep = self.inst.dependency_issues()
            if dep: lines = ["⚠ MISSING DEPENDENCIES:"] + [f"   {d}" for d in dep] + [""] + lines
            if not ov and not c["dupes"] and not dep: lines.append("✔ No conflicts found.")
            self.out.setPlainText("\n".join(lines))
        bg(self.inst.conflicts, done)

# ================================================================= Library
class LibraryDialog(QDialog):
    """The shared mod library: every downloaded/local mod, who uses it, details, add/remove."""
    def __init__(self, parent=None, inst=None):
        super().__init__(parent); self.inst = inst; self.setWindowTitle("Mod library"); self.resize(900, 560)
        v = QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(10)
        self.head = QLabel(); self.head.setObjectName("muted"); v.addWidget(self.head)
        self.filter = QLineEdit(); self.filter.setPlaceholderText("Filter library…"); self.filter.textChanged.connect(self.fill); v.addWidget(self.filter)
        body = QHBoxLayout(); body.setSpacing(12); v.addLayout(body, 1)
        self.lst = QListWidget(); self.lst.currentRowChanged.connect(self.show_detail); body.addWidget(self.lst, 5)
        self.detail = QPlainTextEdit(); self.detail.setReadOnly(True); self.detail.setFont(QFont("monospace", 10)); body.addWidget(self.detail, 4)
        row = QHBoxLayout()
        for t, f, o in [("＋ Add files…", self.add_files, "primary"), ("＋ Add to " + (inst.name if inst else "instance"), self.add_to, "ghost"),
                        ("Show in folder", self.reveal, "ghost"), ("🗑 Delete", self.delete, "ghost"), ("🧹 Delete unused", self.delete_unused, "ghost")]: row.addWidget(mk(t, o, f))
        row.addStretch(); row.addWidget(mk("Close", "ghost", self.accept)); v.addLayout(row)
        self.status = QLabel(""); self.status.setObjectName("muted"); v.addWidget(self.status)
        self.items = []; self.refresh()
    def refresh(self):
        self.all = core.library_items(); tot = sum(i["size"] for i in self.all)
        self.head.setText(f"{len(self.all)} mod(s) · {fmt_size(tot)} · stored once, shared by all instances — {core.lib_dir()}")
        self.fill()
    def fill(self):
        q = self.filter.text().lower(); self.items = [i for i in self.all if q in i["name"].lower() or q in str(i["info"].get("title", "")).lower()]
        self.lst.clear()
        for it in self.items:
            n = len(it["used_by"]); tag = f"used by {n}" if n else "unused"
            self.lst.addItem(f"{it['info'].get('title') or it['name']}    ·  {fmt_size(it['size'])}  ·  {tag}")
        self.detail.setPlainText("")
    def cur(self):
        r = self.lst.currentRow(); return self.items[r] if 0 <= r < len(self.items) else None
    def show_detail(self, _=None):
        it = self.cur()
        if not it: return
        inf = it["info"]; lines = [f"File:      {it['name']}", f"Size:      {fmt_size(it['size'])}" + ("  (folder mod)" if it["dir"] else ""),
            f"Mod name:  {inf.get('name', '?')}", f"Title:     {inf.get('title', '')}", f"Author:    {inf.get('author', '')}", f"Version:   {inf.get('version', '')}",
            f"Priority:  {inf.get('priority', 0)}", f"Requires:  {', '.join(map(str, inf.get('requires') or [])) or '—'}", "", (inf.get("description") or "").strip(), "",
            "Used by:   " + (", ".join(it["used_by"]) if it["used_by"] else "no instance")]
        self.detail.setPlainText("\n".join(lines))
    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Add mods to the library", str(Path.home()), "Mods (*.pak *.zip)")
        for f in fs:
            try: core.lib_add(Path(f))
            except Exception as e: self.status.setText(f"Failed: {e}")
        self.refresh()
    def add_to(self):
        it = self.cur(); inst = self.inst
        if not it: return
        if not inst: self.status.setText("Select an instance in the main window first."); return
        if any(m.source == "local" and m.file == it["name"] for m in inst.mods): self.status.setText("Already in that instance."); return
        inst.mods.append(core.Mod(title=it["info"].get("title") or Path(it["name"]).stem, source="local", file=it["name"])); inst.save()
        self.status.setText(f"Added to {inst.name}."); self.refresh()
    def reveal(self):
        it = self.cur(); core.pf.open_path(it["path"].parent if it else core.lib_dir())
    def _confirm_delete(self, it):
        if it["used_by"]:
            msg = (f"“{it['name']}” is used by: {', '.join(it['used_by'])}.\n\nIf you delete it, those instances keep the entry but it will show as MISSING "
                   "and won't be loaded until you add the file again.\n\nDelete it anyway?")
        else: msg = f"Delete “{it['name']}” from the library? Nothing uses it."
        return QMessageBox.question(self, "Delete mod", msg) == QMessageBox.Yes
    def delete(self):
        it = self.cur()
        if not it or not self._confirm_delete(it): return
        try: core.library_delete(it["name"]); self.status.setText(f"Deleted {it['name']}.")
        except Exception as e: self.status.setText(f"Failed: {e}")
        self.refresh()
    def delete_unused(self):
        un = [i for i in self.all if not i["used_by"]]
        if not un: self.status.setText("Nothing unused."); return
        if QMessageBox.question(self, "Delete unused", f"Delete {len(un)} unused mod(s) ({fmt_size(sum(i['size'] for i in un))})?") != QMessageBox.Yes: return
        for i in un:
            try: core.library_delete(i["name"])
            except Exception: pass
        self.refresh()

def fmt_size(n):
    from .downloads import fmt_bytes
    return fmt_bytes(n)

# ================================================================= Overrides (mod configs)
class CustomizeDialog(QDialog):
    """Pick a file from one of the instance's mods to copy out and edit."""
    def __init__(self, inst, parent=None):
        super().__init__(parent); self.inst = inst; self.setWindowTitle("Customize a mod file"); self.resize(560, 480)
        v = QVBoxLayout(self)
        self.mod = QComboBox(); self.mods = [m for m in inst.mods if (p := inst.pak_for(m)) and p.exists()]
        for m in self.mods: self.mod.addItem(m.title)
        self.filter = QLineEdit(); self.filter.setPlaceholderText("Filter files… (e.g. .config, .patch, recipes)")
        self.lst = QListWidget(); self.scope = QComboBox(); self.scope.addItems(["Only this instance", "Shared by all instances"])
        for w in (QLabel("Mod:"), self.mod, self.filter, self.lst, QLabel("Apply to:"), self.scope): v.addWidget(w)
        b = QHBoxLayout(); b.addStretch(); b.addWidget(mk("Cancel", "ghost", self.reject)); b.addWidget(mk("Copy out & edit", "primary", self.accept)); v.addLayout(b)
        self.mod.currentIndexChanged.connect(self.load); self.filter.textChanged.connect(self.fill); self.lst.itemDoubleClicked.connect(lambda _: self.accept())
        self.assets = []; self.load()
    def load(self):
        self.assets = []
        if self.mods:
            try: self.assets = sorted(a for a in core.paklib.read(self.inst.pak_for(self.mods[self.mod.currentIndex()]))["files"] if not a.endswith("/_metadata"))
            except Exception: pass
        self.fill()
    def fill(self):
        q = self.filter.text().lower(); self.lst.clear()
        shown = [a for a in self.assets if q in a.lower()]
        for a in shown[:600]: self.lst.addItem(a)
    def result_pick(self):
        it = self.lst.currentItem()
        return (self.mods[self.mod.currentIndex()], it.text(), self.scope.currentIndex() == 1) if it and self.mods else None

class OverridesPanel(QWidget):
    CHIP = {"modified": "✎ modified", "unchanged": "= unchanged", "stale": "⚠ mod updated", "custom": "＋ custom"}
    def __init__(self, inst):
        super().__init__(); self.inst = inst; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        info = QLabel("Edit mod configs/assets here without touching the shared mod files. Only files you actually change are applied at launch, "
                      "and only those are carried along when you copy or export this instance. “Shared” overrides apply to every instance.")
        info.setWordWrap(True); info.setObjectName("muted"); v.addWidget(info)
        top = QHBoxLayout()
        for t, f, o in [("＋ Customize a mod file…", self.customize, "primary"), ("＋ Add custom file…", self.add_custom, "ghost"),
                        ("🧹 Prune unchanged", self.prune, "ghost")]: top.addWidget(mk(t, o, f))
        top.addStretch(); v.addLayout(top)
        self.lst = QListWidget(); self.lst.setMinimumHeight(260); self.lst.itemDoubleClicked.connect(lambda _: self.edit()); v.addWidget(self.lst)
        row = QHBoxLayout()
        for t, f in [("Edit", self.edit), ("Show folder", self.reveal), ("Make shared ⇄ instance", self.move), ("Reset", self.reset)]: row.addWidget(mk(t, "ghost", f))
        row.addStretch(); v.addLayout(row); self.status = QLabel(""); self.status.setObjectName("muted"); v.addWidget(self.status)
        self.refresh()
    def refresh(self):
        self.es = overrides.entries(self.inst); self.lst.clear()
        for e in self.es:
            self.lst.addItem(f"{'🌐 shared  ' if e['shared'] else '      this   '}  {e['asset']}    [{self.CHIP[e['status']]}]" + (f"   · {e['mod']}" if e["mod"] else ""))
        if not self.es: self.lst.addItem("No overrides yet — use “Customize a mod file…”.")
    def cur(self):
        r = self.lst.currentRow(); return self.es[r] if 0 <= r < len(self.es) else None
    def customize(self):
        d = CustomizeDialog(self.inst, self)
        if d.exec() != QDialog.Accepted: return
        pick = d.result_pick()
        if not pick: return
        try: path = overrides.customize(self.inst, *pick)
        except Exception as e: self.status.setText(f"Failed: {e}"); return
        self.refresh(); core.pf.open_path(path); self.status.setText(f"Copied to {path} — edit it, changes apply at next launch.")
    def add_custom(self):
        a, ok = QInputDialog.getText(self, "Custom file", "Asset path inside the game (e.g. /items/generic/foo.patch):")
        if not ok or not a.strip(): return
        a = "/" + a.strip().lstrip("/")
        f, _ = QFileDialog.getOpenFileName(self, "Source file (cancel for an empty file)", str(Path.home()))
        shared = QMessageBox.question(self, "Scope", "Apply to ALL instances (shared)?") == QMessageBox.Yes
        try: path = overrides.add_custom(self.inst, a, Path(f) if f else None, shared)
        except Exception as e: self.status.setText(f"Failed: {e}"); return
        self.refresh(); self.status.setText(f"Created {path}")
    def edit(self):
        e = self.cur()
        if e: core.pf.open_path(e["path"])
    def reveal(self):
        e = self.cur()
        if e: core.pf.open_path(e["path"].parent)
    def move(self):
        e = self.cur()
        if not e: return
        try: overrides.move_scope(self.inst, e["asset"], not e["shared"])
        except Exception as ex: self.status.setText(str(ex))
        self.refresh()
    def reset(self):
        e = self.cur()
        if e and QMessageBox.question(self, "Reset", f"Delete your override of {e['asset']}?") == QMessageBox.Yes:
            overrides.reset(self.inst, e["asset"], e["shared"]); self.refresh()
    def prune(self):
        n = overrides.prune_unchanged(self.inst); self.refresh(); self.status.setText(f"Removed {n} unchanged copy(ies).")

# ================================================================= Settings
class ImageRow(QWidget):
    def __init__(self, inst, which, label, on_change, w, h):
        super().__init__(); self.inst, self.which, self.on_change = inst, which, on_change
        l = QHBoxLayout(self); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(10)
        self.prev = QLabel(); self.prev.setFixedSize(w, h); self.prev.setAlignment(Qt.AlignCenter); self.prev.setStyleSheet(f"background:{gui.PANEL};border:1px solid {gui.LINE};border-radius:6px"); l.addWidget(self.prev)
        c = QVBoxLayout(); c.addWidget(QLabel(label)); r = QHBoxLayout(); r.addWidget(mk("Choose image…", "ghost", self.choose)); r.addWidget(mk("Reset", "ghost", self.reset)); r.addStretch(); c.addLayout(r); l.addLayout(c, 1)
        self.show_prev(w, h)
    def show_prev(self, w, h):
        f = self.inst.image_path(self.which)
        if f:
            pm = QPixmap(str(f)); self.prev.setPixmap(pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)) if not pm.isNull() else self.prev.setText("invalid")
        else: self.prev.setPixmap(QPixmap()); self.prev.setText("default")
    def choose(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose image", str(Path.home()), "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if f: self.inst.set_image(self.which, Path(f)); self.show_prev(self.prev.width(), self.prev.height()); self.on_change()
    def reset(self): self.inst.set_image(self.which, None); self.show_prev(self.prev.width(), self.prev.height()); self.on_change()

class SettingsPanel(QWidget):
    def __init__(self, inst, on_change, on_renamed):
        super().__init__(); self.inst, self.on_change, self.on_renamed = inst, on_change, on_renamed
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(14)
        f = QFormLayout(); f.setSpacing(10); f.setLabelAlignment(Qt.AlignLeft)
        nr = QHBoxLayout(); self.name = QLineEdit(inst.name); nr.addWidget(self.name, 1); nr.addWidget(mk("Rename", "ghost", self.rename)); f.addRow("Name", nr)
        self.game = QComboBox()
        for k, n in core.GAME_NAMES.items(): self.game.addItem(n + ("" if k in core.find_games() else " (not installed)"), k)
        self.game.setCurrentIndex(list(core.GAME_NAMES).index(inst.game) if inst.game in core.GAME_NAMES else 0); self.game.currentIndexChanged.connect(self.save); f.addRow("Game", self.game)
        self.group = QComboBox(); self.group.setEditable(True); self.group.addItems([""] + core.all_groups()); self.group.setCurrentText(inst.group); self.group.lineEdit().editingFinished.connect(self.save_group); self.group.activated.connect(lambda _: self.save_group()); f.addRow("Group", self.group)
        self.args = QLineEdit(inst.extra_args); self.args.setPlaceholderText("extra command-line arguments"); self.args.editingFinished.connect(self.save); f.addRow("Launch args", self.args)
        self.ab = QCheckBox("Back up saves automatically before every launch (keeps the last 10)"); self.ab.setChecked(inst.auto_backup); self.ab.toggled.connect(self.save); f.addRow("Safety", self.ab)
        v.addLayout(f)
        self.bgrow = ImageRow(inst, "background", "Background image (hero banner)", on_change, 240, 100); v.addWidget(self.bgrow)
        self.icrow = ImageRow(inst, "icon", "Icon (instance list)", on_change, 72, 72); v.addWidget(self.icrow)
        note = QLabel("Note: if you also subscribe to Workshop mods in Steam, Steam may load them in every instance. For isolated instances use the steamcmd download route (Settings)."); note.setObjectName("muted"); note.setWordWrap(True); v.addWidget(note); v.addStretch()
    def save(self, *_):
        self.inst.game = self.game.currentData(); self.inst.extra_args = self.args.text(); self.inst.auto_backup = self.ab.isChecked(); self.inst.save()
    def save_group(self):
        g = self.group.currentText().strip()
        if g != self.inst.group: core.set_group(self.inst, g); self.on_change()
    def rename(self):
        n = self.name.text().strip()
        if not n or core.safe(n) == self.inst.name: return
        try: core.rename_instance(self.inst, n)
        except ValueError as e: QMessageBox.warning(self, "Rename", str(e)); return
        self.on_renamed(self.inst.name)

# ================================================================= Saves & logs
class ServerConfigDialog(QDialog):
    """Edit starbound_server.config safely: JSON is validated and the previous file kept as .bak (Starbound discards a broken file)."""
    def __init__(self, inst, parent=None):
        super().__init__(parent); self.inst = inst; self.setWindowTitle(f"Server config — {inst.name}"); self.resize(680, 560)
        v = QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 16)
        self.path = inst.server_config()
        info = QLabel(f"{self.path}\nCreated by the server on its first start. Saving validates the JSON and keeps the previous version as .bak."); info.setObjectName("muted"); info.setWordWrap(True); v.addWidget(info)
        self.ed = QPlainTextEdit(); self.ed.setFont(QFont("monospace", 10)); v.addWidget(self.ed, 1)
        self.msg = QLabel(""); self.msg.setObjectName("muted"); v.addWidget(self.msg)
        r = QHBoxLayout()
        for t, f, o in [("Save", self.save, "primary"), ("Restore previous (.bak)", self.restore, "ghost"), ("Reload from disk", self.load, "ghost"), ("Create starter config", self.starter, "ghost")]: r.addWidget(mk(t, o, f))
        r.addStretch(); r.addWidget(mk("Close", "ghost", self.accept)); v.addLayout(r); self.load()
    def load(self):
        if self.path.exists(): self.ed.setPlainText(self.path.read_text(errors="replace")); self.msg.setText("")
        else: self.ed.setPlainText(""); self.msg.setText("No server config yet — start the server once, it creates one.")
    def save(self):
        try: core.save_server_config(self.inst, self.ed.toPlainText()); self.msg.setText("Saved ✓ (restart the server to apply)")
        except ValueError as e: self.msg.setText(f"Not saved — invalid JSON: {e}")
        except OSError as e: self.msg.setText(f"Not saved: {e}")
    def starter(self):
        if self.ed.toPlainText().strip() and QMessageBox.question(self, "Starter config", "Replace the text in the editor with a starter config?") != QMessageBox.Yes: return
        self.ed.setPlainText(json.dumps({**core.SERVER_DEFAULTS, "serverName": f"{self.inst.name} server"}, indent=2))
        self.msg.setText("Starter config loaded — press Save. Full vanilla defaults.")
    def restore(self):
        bak = self.path.with_name(self.path.name + ".bak")
        if not bak.exists(): self.msg.setText("No .bak yet."); return
        self.ed.setPlainText(bak.read_text(errors="replace")); self.msg.setText("Loaded the previous version — press Save to keep it.")

class SavesPanel(QWidget):
    def __init__(self, inst, play=None, play_server=None):
        super().__init__(); self.inst = inst; self.play = play; self.play_server = play_server; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        h = QLabel("SAVES"); h.setObjectName("muted"); h.setStyleSheet("font-weight:800;letter-spacing:2px;font-size:11px"); v.addWidget(h)
        r = QHBoxLayout(); r.addWidget(mk("Back up now", "primary", self.backup)); r.addWidget(mk("Restore selected", "ghost", self.restore)); r.addWidget(mk("Open saves folder", "ghost", lambda: (inst.storage.mkdir(parents=True, exist_ok=True), core.pf.open_path(inst.storage)))); r.addStretch(); v.addLayout(r)
        self.lst = QListWidget(); self.lst.setMaximumHeight(130); v.addWidget(self.lst)
        h = QLabel("DEDICATED SERVER (optional)"); h.setObjectName("muted"); h.setStyleSheet("font-weight:800;letter-spacing:2px;font-size:11px"); v.addWidget(h)
        r = QHBoxLayout(); r.addWidget(mk("▶ Start server", "ghost", lambda: self.play_server and self.play_server(inst.name))); r.addWidget(mk("Server config…", "ghost", self.server_cfg))
        r.addWidget(mk("Check port", "ghost", self.check_port)); r.addWidget(mk("Server log", "ghost", lambda: self.txt.setPlainText(core.read_server_log(inst)))); self.srv = QLabel(""); self.srv.setObjectName("muted"); r.addWidget(self.srv, 1); v.addLayout(r)
        h = QLabel("LOG"); h.setObjectName("muted"); h.setStyleSheet("font-weight:800;letter-spacing:2px;font-size:11px"); v.addWidget(h)
        r = QHBoxLayout(); r.addWidget(mk("🔍 Find the problem mod…", "ghost", self.bisect)); r.addWidget(mk("🔎 Blame errors", "ghost", self.blame)); r.addWidget(mk("⟳ Refresh", "ghost", self.log)); r.addWidget(mk("Open logs folder", "ghost", lambda: core.pf.open_path(inst.dir))); r.addStretch(); v.addLayout(r)
        self.txt = QPlainTextEdit(); self.txt.setReadOnly(True); self.txt.setFont(QFont("monospace", 9)); self.txt.setMinimumHeight(260); v.addWidget(self.txt)
        self.refresh(); self.log()
    def refresh(self):
        self.lst.clear()
        for p in core.list_backups(self.inst): self.lst.addItem(f"{p.stem[6:]}   ({p.stat().st_size // 1024} KB)"); self.lst.item(self.lst.count() - 1).setData(Qt.UserRole, str(p))
    def backup(self):
        if not self.inst.storage.exists(): QMessageBox.information(self, "Backup", "No saves yet — launch the game first."); return
        core.backup_saves(self.inst); self.refresh()
    def restore(self):
        it = self.lst.currentItem()
        if not it: return
        msg = "Replace the current saves with this backup?\n(The current saves are backed up first.)"
        df = core.backup_mod_diff(self.inst, Path(it.data(Qt.UserRole)))
        if df and (df["missing_now"] or df["new_since"]):
            msg += "\n\nThe mod set differs from when this backup was made:"
            if df["missing_now"]: msg += "\n• Missing now: " + ", ".join(df["missing_now"][:10]) + (" …" if len(df["missing_now"]) > 10 else "")
            if df["new_since"]: msg += "\n• Added since: " + ", ".join(df["new_since"][:10]) + (" …" if len(df["new_since"]) > 10 else "")
            msg += "\nContent from missing mods can break in the restored world."
        if QMessageBox.question(self, "Restore", msg) == QMessageBox.Yes:
            core.restore_backup(self.inst, Path(it.data(Qt.UserRole))); self.refresh()
    def server_cfg(self):
        d = ServerConfigDialog(self.inst, self); d.setStyleSheet(self.window().styleSheet()); d.exec()
    def check_port(self):
        port = core.server_port(self.inst); ok = core.port_open(port)
        self.srv.setText(f"Port {port}: " + ("● accepting connections on this PC" if ok else "○ nothing listening (server not running?)"))
    def bisect(self):
        if not self.play: return
        d = BisectDialog(self.inst, self.play, self); d.setStyleSheet(self.window().styleSheet()); d.exec()
        w = self.window()
        if hasattr(w, "reload"): w.reload()
    def blame(self):
        b = core.blame_log(self.inst); L = ["Assets named in [Error]/[Warn] log lines, matched to the mod that provides them:", ""]
        for t, n in b["mods"]: L.append(f"  {t}: {n} mention(s), e.g. {b['samples'][t]}")
        if not b["mods"]: L.append("  (none matched an enabled mod)")
        if b["unknown"]:
            L += ["", "Not provided by any enabled mod (missing/vanilla?):"] + [f"  {a}  ×{n}" for a, n in b["unknown"]]
        self.txt.setPlainText("\n".join(L))
    def log(self):
        self.txt.setPlainText(core.read_log(self.inst)); self.txt.verticalScrollBar().setValue(self.txt.verticalScrollBar().maximum())

# ================================================================= Crash bisect
class BisectDialog(QDialog):
    """Guided binary search for the mod that causes a crash/problem (assumes ONE culprit). Your toggles are restored afterwards."""
    def __init__(self, inst, play, parent=None):
        super().__init__(parent); self.inst = inst; self.play = play; self.setWindowTitle(f"Find the problem mod — {inst.name}"); self.resize(560, 420)
        self.bak = inst.dir / "bisect-backup.json"
        core.recover_bisect()                                  # a previous run that never finished: restore first
        inst.mods = core.Instance.load(inst.dir).mods
        self.bak.write_text(json.dumps({core.mod_key(m): m.enabled for m in inst.mods})); self.orig = json.loads(self.bak.read_text())
        self.S = [m.title for m in inst.mods if self.orig.get(core.mod_key(m)) and inst.mod_state(m) == "ok"]
        self.T = []; self.culprit = None; self.steps = 0
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(10)
        self.info = QLabel(); self.info.setWordWrap(True); v.addWidget(self.info)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        r = QHBoxLayout()
        self.b_launch = mk("▶ Launch this test", "primary", lambda: self.play(self.inst.name)); r.addWidget(self.b_launch)
        self.b_bad = mk("💥 Problem still happens", "ghost", lambda: self.answer(True)); r.addWidget(self.b_bad)
        self.b_ok = mk("✔ Everything fine", "ghost", lambda: self.answer(False)); r.addWidget(self.b_ok); v.addLayout(r)
        r2 = QHBoxLayout(); self.b_dis = mk("Disable the culprit", "ghost", self.disable_culprit); self.b_dis.hide(); r2.addWidget(self.b_dis)
        r2.addStretch(); r2.addWidget(mk("Restore my mods & close", "ghost", self.finish)); v.addLayout(r2)
        if len(self.S) < 2: self.info.setText("Need at least two enabled, downloaded mods to search."); self.b_launch.setEnabled(False); self.b_bad.setEnabled(False); self.b_ok.setEnabled(False)
        else: self.next_test()
    def apply(self, enabled_titles):
        for m in self.inst.mods: m.enabled = m.title in enabled_titles
        self.inst.save()
    def next_test(self):
        if len(self.S) == 1:
            self.culprit = self.S[0]; self.apply(set())
            self.info.setText(f"Most likely culprit: “{self.culprit}”. (Assumes a single problem mod; if the problem needs two mods together, test again after removing it.)")
            self.lst.clear(); self.lst.addItem(self.culprit)
            for b in (self.b_launch, self.b_bad, self.b_ok): b.setEnabled(False)
            self.b_dis.show(); return
        self.T = self.S[:len(self.S) // 2]; self.apply(set(self.T)); self.steps += 1
        self.info.setText(f"Step {self.steps}: {len(self.T)} of {len(self.S)} suspect mods are enabled (everything else is off). Launch, check whether the problem happens, close the game, then answer.")
        self.lst.clear()
        for t in self.T: self.lst.addItem(t)
    def answer(self, bad):
        self.S = self.T if bad else self.S[len(self.S) // 2:]
        self.next_test()
    def disable_culprit(self):
        self.orig = {core.mod_key(m): (False if m.title == self.culprit else self.orig.get(core.mod_key(m), m.enabled)) for m in self.inst.mods}; self.bak.write_text(json.dumps(self.orig)); self.finish()
    def finish(self):
        fresh = core.Instance.load(self.inst.dir)                 # re-read: the mod list may have changed meanwhile
        for m in fresh.mods: m.enabled = bool(self.orig.get(core.mod_key(m), m.enabled))
        fresh.save(); self.inst.mods = fresh.mods
        self.bak.unlink(missing_ok=True); self.accept()
    def reject(self): self.finish()

# ================================================================= Share / import code dialogs
class ShareDialog(QDialog):
    def __init__(self, inst, parent=None):
        super().__init__(parent); self.inst = inst; self.setWindowTitle(f"Share “{inst.name}”"); self.resize(640, 420)
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(10)
        v.addWidget(QLabel("<b>Long code</b> — works offline, contains the Workshop mod list and settings. Local .pak files can't be shared by code (use Export pack)."))
        self.long = QPlainTextEdit(share.encode(inst)); self.long.setReadOnly(True); self.long.setMaximumHeight(120); v.addWidget(self.long)
        r = QHBoxLayout(); r.addWidget(mk("Copy long code", "primary", lambda: self.copy(self.long.toPlainText()))); r.addStretch(); v.addLayout(r)
        n = sum(1 for m in inst.mods if m.source == "local")
        if n: w = QLabel(f"⚠ {n} local mod(s) are not included in the code."); w.setStyleSheet(f"color:{gui.WARN}"); v.addWidget(w)
        v.addWidget(QLabel("<b>Short code</b> — easier to send. Uploads the long code (mod IDs and names only) to dpaste.com, where it stays for 30 days."))
        self.short = QLineEdit(); self.short.setReadOnly(True); self.short.setPlaceholderText("not created yet"); v.addWidget(self.short)
        r = QHBoxLayout(); self.mk_btn = mk("Create short code…", "ghost", self.make_short); r.addWidget(self.mk_btn); r.addWidget(mk("Copy short code", "ghost", lambda: self.copy(self.short.text()))); r.addStretch(); v.addLayout(r)
        self.st = QLabel(); self.st.setObjectName("muted"); v.addWidget(self.st); v.addStretch()
    def copy(self, t): QApplication.clipboard().setText(t); self.st.setText("Copied to clipboard.")
    def make_short(self):
        if QMessageBox.question(self, "Upload", "Upload this modpack code to dpaste.com (public, 30 days)?\nOnly the Workshop mod IDs/names and settings are sent.") != QMessageBox.Yes: return
        self.st.setText("Uploading…")
        def done(r):
            if isinstance(r, Exception): self.st.setText(f"Upload failed: {r}  (the long code still works)"); return
            self.short.setText(r); self.st.setText("Done — send this short code.")
        code = self.long.toPlainText(); bg(lambda: share.upload(code), done)

class ImportCodeDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Import from code"); self.resize(560, 300); self.result_inst = None
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(10)
        v.addWidget(QLabel("Paste a Starport modpack code (long “SFP1.…” or short “SFS1.…”)"))
        self.code = QPlainTextEdit(); v.addWidget(self.code, 1)
        self.name = QLineEdit(); self.name.setPlaceholderText("Instance name (optional)"); v.addWidget(self.name)
        self.st = QLabel(); self.st.setObjectName("muted"); self.st.setWordWrap(True); v.addWidget(self.st)
        r = QHBoxLayout(); r.addStretch(); r.addWidget(mk("Cancel", "ghost", self.reject)); self.go = mk("Import", "primary", self.run); r.addWidget(self.go); v.addLayout(r)
    def run(self):
        c = self.code.toPlainText().strip()
        if not c: return
        self.go.setEnabled(False); self.st.setText("Importing…")
        def done(r):
            self.go.setEnabled(True)
            if isinstance(r, Exception): self.st.setText(f"Failed: {r}"); return
            self.result_inst = r; self.accept()
        nm = self.name.text().strip() or None; bg(lambda: core.import_code(c, nm), done)

# ================================================================= app settings: installer
class InstallDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Install OpenStarbound"); self.resize(520, 260)
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(10)
        g = core.find_games(); self.van = g.get("starbound"); self.target = core.DATA / "OpenStarbound"
        v.addWidget(QLabel(f"Downloads the latest OpenStarbound client for your system into:\n{self.target}\nand adds the base game assets from your Starbound copy."))
        w = QLabel("✔ Starbound found: " + str(self.van) if self.van else "✖ Starbound (vanilla) not found — install it from Steam first."); w.setStyleSheet(f"color:{gui.GOOD if self.van else gui.WARN}"); v.addWidget(w)
        self.bar = QProgressBar(); self.bar.setRange(0, 100); self.bar.hide(); v.addWidget(self.bar)
        self.st = QLabel(); self.st.setObjectName("muted"); self.st.setWordWrap(True); v.addWidget(self.st); v.addStretch()
        r = QHBoxLayout(); r.addStretch(); r.addWidget(mk("Close", "ghost", self.reject)); self.go = mk("Download && install", "primary", self.run); self.go.setEnabled(bool(self.van)); r.addWidget(self.go); v.addLayout(r)
        bus.prog.connect(self.on_prog)
    def on_prog(self, t):
        if t.startswith("%"): self.bar.setVisible(True); self.bar.setValue(int(float(t[1:])))
        else: self.st.setText(t)
    def run(self):
        self.go.setEnabled(False)
        def prog(got, total):
            if total: bus.prog.emit(f"%{got * 100 / total:.0f}")
        def done(r):
            self.go.setEnabled(True)
            if isinstance(r, Exception): self.st.setText(f"Failed: {r}"); return
            self.bar.setValue(100); self.st.setText(f"Installed → {r}")
        bg(lambda: sources.install_openstarbound(self.target, self.van, prog, lambda t: bus.prog.emit(t)), done)


# ================================================================= download progress widgets
from PySide6.QtCore import QPoint
from .downloads import manager, fmt_bytes

def _bar_css(h, radius):
    return (f"QProgressBar{{background:{gui.LINE};border:none;border-radius:{radius}px;height:{h}px;max-height:{h}px;text-align:center;color:white;font-size:11px;font-weight:700}}"
            f"QProgressBar::chunk{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {gui.ACCENT},stop:1 {gui.ACCENT3});border-radius:{radius}px}}")

class DlPopup(QFrame):
    """Hover card: every mod of the job with its own size-based bar."""
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(f"DlPopup{{background:{gui.PANEL};border:1px solid {gui.ACCENT};border-radius:{gui.R}px}}" + gui.make_style().split("QMainWindow")[0])
        self.v = QVBoxLayout(self); self.v.setContentsMargins(14, 12, 14, 12); self.v.setSpacing(8); self.rows = {}; self.built = False; self.summary = None; self.setMinimumWidth(420)
    def update_job(self, job):
        cur = job.downloading()
        ids = [m.id for m in cur]
        if not self.built or list(self.rows) != ids:
            self.built = True
            while self.v.count():
                w = self.v.takeAt(0).widget()
                if w: w.deleteLater()
            self.rows = {}
            for m in cur:
                box = QWidget(); l = QVBoxLayout(box); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(2)
                top = QHBoxLayout(); n = QLabel(m.title); n.setStyleSheet("font-weight:700"); top.addWidget(n, 1); st = QLabel(); st.setObjectName("muted"); top.addWidget(st); l.addLayout(top)
                b = QProgressBar(); b.setRange(0, 1000); b.setTextVisible(False); b.setStyleSheet(_bar_css(8, 4)); l.addWidget(b)
                self.v.addWidget(box); self.rows[m.id] = (b, st)
            self.summary = QLabel(); self.summary.setObjectName("muted"); self.v.addWidget(self.summary)
        for m in cur:
            b, st = self.rows[m.id]; frac = (m.done / m.total) if m.total else 0.0
            b.setValue(int(min(1.0, frac) * 1000))
            st.setText(f"{fmt_bytes(m.done)} / {fmt_bytes(m.total)}" if m.total else fmt_bytes(m.done) if m.done else "starting…")
        done, failed, queued = job.counts()
        if not cur: self.summary.setText("Preparing download…" if queued or job.state != "running" else f"{done} of {len(job.mods)} done" + (f"  ·  {failed} failed" if failed else ""))
        else: self.summary.setText(f"{done} of {len(job.mods)} done  ·  {queued} queued" + (f"  ·  {failed} failed" if failed else ""))
        self.adjustSize()

class DlBar(QProgressBar):
    """Thin untitled bar for the whole job (weighted by bytes). Hover shows per-mod bars."""
    def __init__(self):
        super().__init__(); self.setRange(0, 1000); self.setFixedHeight(22); self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(_bar_css(22, 11)); self.pop = None; self.job = None; self.hide()
    def set_job(self, job):
        self.job = job
        if job is None: self.hide(); self._hide_pop(); return
        self.show(); frac = job.fraction if job.state != "done" else 1.0
        self.setValue(int(min(1.0, frac) * 1000))
        if job.state == "preparing" or job.state == "queued": txt = "Preparing download…"
        elif job.active and job.total: txt = f"{fmt_bytes(job.done)} / {fmt_bytes(job.total)}  ·  {frac * 100:.0f}%  ·  {fmt_bytes(manager.rate)}/s"
        elif job.active: txt = f"{fmt_bytes(job.bytes_done)} downloaded  ·  {fmt_bytes(manager.rate)}/s"
        elif job.state == "cancelled": txt = "Download cancelled"
        elif job.state == "done": txt = "✔ Download finished" + (f" — {job.error}" if job.error else "")
        else: txt = f"✖ {job.error or job.state}"
        self.setFormat(txt)
        if self.pop and self.pop.isVisible():
            self.pop.update_job(job); self.pop.move(self.mapToGlobal(QPoint(0, -self.pop.height() - 8)))
    def enterEvent(self, e):
        if self.job:
            if not self.pop: self.pop = DlPopup()
            self.pop.update_job(self.job); self.pop.adjustSize()
            self.pop.move(self.mapToGlobal(QPoint(0, -self.pop.height() - 8))); self.pop.show()      # opens upward (bar is at the bottom)
        super().enterEvent(e)
    def leaveEvent(self, e): self._hide_pop(); super().leaveEvent(e)
    def _hide_pop(self):
        if self.pop: self.pop.hide()

class DlStatus(QFrame):
    """Sidebar card: 'Downloading · rate' with the current instance and a slim bar."""
    def __init__(self):
        super().__init__(); self.setObjectName("card"); l = QVBoxLayout(self); l.setContentsMargins(12, 9, 12, 10); l.setSpacing(3)
        self.t = QLabel(); self.t.setStyleSheet("font-weight:800"); l.addWidget(self.t)
        self.s = QLabel(); self.s.setObjectName("muted"); self.s.setStyleSheet("font-size:11px"); l.addWidget(self.s)
        self.b = QProgressBar(); self.b.setRange(0, 1000); self.b.setTextVisible(False); self.b.setStyleSheet(_bar_css(6, 3)); l.addWidget(self.b); self.hide()
    def refresh(self):
        j = manager.current
        if j is None: self.hide(); return
        self.show(); q = sum(1 for x in manager.jobs if x.state == "queued")
        if j.state == "running": self.t.setText(f"⇩ Downloading · {fmt_bytes(manager.rate)}/s")
        else: self.t.setText("⇩ Downloading · preparing…")
        self.s.setText(f"{j.inst} · {len(j.mods)} mods · " + (f"{fmt_bytes(j.done)} / {fmt_bytes(j.total)}" if j.total else f"{fmt_bytes(j.bytes_done)} downloaded") + (f"  (+{q} queued)" if q else ""))
        self.b.setValue(int(min(1.0, j.fraction) * 1000))
