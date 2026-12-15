"""Main window: instance bars on the left, workspace on the right."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QStackedWidget, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QScrollArea, QFrame
from . import core, gui
from .gui import (ModsPanel as ModsPanelRef, Base, chip, clear, star_icon, fmt_time, THEMES, use, make_style)

def btn(text, obj="ghost", fn=None, tip=None):
    b = QPushButton(text); b.setObjectName(obj); b.setCursor(Qt.PointingHandCursor)
    if fn: b.clicked.connect(lambda _=False: fn())
    if tip: b.setToolTip(tip)
    return b

def scroller(layout_cls=QVBoxLayout, spacing=8):
    sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); host = QWidget(); lay = layout_cls(host)
    lay.setSpacing(spacing); lay.setContentsMargins(0, 0, 6, 0); sc.setWidget(host); return sc, lay

def gname(i): return core.GAME_NAMES[i.game]
def gcol(i): return gui.ACCENT2 if i.game == "openstarbound" else "#6ab0ff"

class Tool(Base):
    """Common helper for windows built around a selected instance."""
    def selected(self):
        ins = self.instances()
        if ins and self.sel not in [i.name for i in ins]: self.sel = ins[0].name
        return self.get(self.sel) if self.sel else None
    def pick(self, n): self.sel = n; self.reload()

THEMES["ember"] = dict(BG="#14151a", PANEL="#1b1c22", CARD="#23252d", LINE="#32343e", TEXT="#eeeef2", MUTED="#9496a3", ACCENT="#ff7a59", ACCENT3="#ffb259", ACCENT2="#7c8cff", GOOD="#4ade80", WARN="#fbbf24", FONT="'Inter','Noto Sans',sans-serif", R=14, ONACC="#1c0b05")

MIME = "application/x-starport-instance"

class InstBar(QFrame):
    """Slim wide row in the instance list (draggable onto groups)."""
    def __init__(self, win, i, selected, running):
        super().__init__(); self.win = win; self.name = i.name; self.group = i.group; self.setFixedHeight(50); self.setCursor(Qt.PointingHandCursor); self.setAcceptDrops(True); self._press = None
        self.setObjectName("instbar")
        self.setStyleSheet(f"#instbar{{background:{gui.CARD if selected else 'transparent'};border:1px solid {gui.ACCENT if selected else 'transparent'};border-radius:{gui.R-2}px}}"
                           f"#instbar:hover{{background:{gui.CARD}}}")
        l = QHBoxLayout(self); l.setContentsMargins(10, 4, 12, 4); l.setSpacing(10)
        ic = QLabel(); ic.setPixmap(gui.inst_icon(i, 32)); ic.setStyleSheet("background:transparent;border:none"); l.addWidget(ic)
        c = QVBoxLayout(); c.setSpacing(0)
        n = QLabel(i.name); n.setStyleSheet("font-weight:700;background:transparent;border:none"); c.addWidget(n)
        sub = QLabel(f"{gname(i)} · {len(i.mods)} mods"); sub.setStyleSheet(f"color:{gui.MUTED};font-size:11px;background:transparent;border:none"); c.addWidget(sub)
        l.addLayout(c, 1)
        if running: d = QLabel("●"); d.setStyleSheet(f"color:{gui.GOOD};background:transparent;border:none"); l.addWidget(d)
        for w in self.findChildren(QLabel): w.setAttribute(Qt.WA_TransparentForMouseEvents)
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self._press = e.position().toPoint()      # select on release, so a drag can start from this widget
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._press is not None:
            self._press = None; self.win.pick(self.name)
    def mouseMoveEvent(self, e):
        from PySide6.QtCore import QMimeData
        from PySide6.QtGui import QDrag
        if self._press is not None and (e.position().toPoint() - self._press).manhattanLength() > 12:
            self._press = None; d = QDrag(self); m = QMimeData(); m.setData(MIME, self.name.encode()); d.setMimeData(m); d.exec(Qt.MoveAction)
    def mouseDoubleClickEvent(self, e): self.win.play(self.name)
    def contextMenuEvent(self, e): self.win.menu(self.name, e.globalPos())
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME): e.acceptProposedAction()
    def dropEvent(self, e):
        self.win.move_to_group(bytes(e.mimeData().data(MIME)).decode(), self.group); e.acceptProposedAction()

class GroupHead(QPushButton):
    def __init__(self, win, name, n, collapsed, ungrouped=False):
        super().__init__(f"{'▸' if collapsed else '▾'}  {name.upper()}   ·   {n}"); self.win = win; self.gname = "" if ungrouped else name; self.ungrouped = ungrouped
        self.setCursor(Qt.PointingHandCursor); self.setAcceptDrops(True)
        self.setStyleSheet(f"QPushButton{{text-align:left;border:none;background:transparent;color:{gui.MUTED};font-weight:800;font-size:11px;letter-spacing:1px;padding:10px 8px 4px 8px}}QPushButton:hover{{color:{gui.TEXT}}}")
        self.clicked.connect(lambda: win.toggle_group(name))
    def contextMenuEvent(self, e):
        if not self.ungrouped: self.win.group_menu(self.gname, e.globalPos())
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME): e.acceptProposedAction(); self.setStyleSheet(self.styleSheet() + f"QPushButton{{background:{gui.CARD}}}")
    def dragLeaveEvent(self, e): self.setStyleSheet(self.styleSheet().replace(f"QPushButton{{background:{gui.CARD}}}", ""))
    def dropEvent(self, e):
        self.win.move_to_group(bytes(e.mimeData().data(MIME)).decode(), self.gname); e.acceptProposedAction()

class WindowK(Tool):
    THEME = "ember"
    TABS = ["Mods", "Browse", "Conflicts", "Configs", "Settings", "Saves & Logs"]
    def __init__(self):
        super().__init__(); self.resize(1320, 820); self.tab = 0; root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        bar = QFrame(); bar.setObjectName("sidebar"); bar.setFixedHeight(60); bar.setStyleSheet(f"#sidebar{{border-right:none;border-bottom:1px solid {gui.LINE}}}")
        h = QHBoxLayout(bar); h.setContentsMargins(20, 0, 20, 0); h.setSpacing(6)
        lg = QLabel(); lg.setPixmap(star_icon(size=30).pixmap(30, 30)); h.addWidget(lg); bl = QLabel("Starport"); bl.setStyleSheet("font-size:17px;font-weight:800;margin-right:14px"); h.addWidget(bl)
        h.addStretch(); imp = btn("⇩ Import ▾", "ghost"); imp.clicked.connect(lambda: self.import_menu(imp)); h.addWidget(imp); h.addWidget(btn("▦ Library", "ghost", self.library)); h.addWidget(btn("⚙ Settings", "ghost", self.settings)); v.addWidget(bar)
        body = QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0); v.addLayout(body, 1)
        left = QFrame(); left.setObjectName("sidebar"); left.setFixedWidth(330); lv = QVBoxLayout(left); lv.setContentsMargins(12, 12, 8, 12); lv.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(6); self.search = QLineEdit(); self.search.setPlaceholderText("Search instances…"); self.search.textChanged.connect(self.reload_list); top.addWidget(self.search, 1)
        gb = btn("▤＋", "ghost", self.new_group, "New group — drag instances onto it"); gb.setStyleSheet("padding:9px 10px"); top.addWidget(gb)
        nb = btn("＋", "primary", self.new, "New instance"); nb.setStyleSheet("padding:9px 14px;font-size:15px"); top.addWidget(nb); lv.addLayout(top)
        self.lsc, self.lst = scroller(spacing=2); self.lsc.setFrameShape(QFrame.NoFrame); lv.addWidget(self.lsc, 1)
        from .panels import DlStatus, DlBar
        hint = QLabel("Drag instances onto groups · right-click for more"); hint.setObjectName("muted"); hint.setStyleSheet("font-size:10px"); hint.setWordWrap(True); lv.addWidget(hint); lv.addWidget(self.toast)
        self.dlstatus = DlStatus(); lv.addWidget(self.dlstatus)                      # very bottom of the sidebar
        body.addWidget(left)
        right = QVBoxLayout(); right.setContentsMargins(0, 0, 0, 0); right.setSpacing(0); body.addLayout(right, 1)
        self.rsc = QScrollArea(); self.rsc.setWidgetResizable(True); self.rsc.setFrameShape(QFrame.NoFrame); right.addWidget(self.rsc, 1)
        foot = QHBoxLayout(); foot.setContentsMargins(34, 8, 34, 12); foot.setSpacing(8)          # pinned footer: never scrolls
        self.dlbar = DlBar(); foot.addWidget(self.dlbar, 1)
        self.dlcancel = btn("✕", "ghost", self.cancel_dl); self.dlcancel.setToolTip("Cancel download"); self.dlcancel.setStyleSheet("padding:2px 10px"); self.dlcancel.hide(); foot.addWidget(self.dlcancel)
        self.dlfoot = QWidget(); self.dlfoot.setLayout(foot); right.addWidget(self.dlfoot)
        self._dl_timer = QTimer(self); self._dl_timer.timeout.connect(self.update_dl); self._dl_timer.start(700)
        self.reload()
    # ---- app-level menus
    def import_menu(self, anchor):
        from PySide6.QtWidgets import QMenu
        use(self.THEME); m = QMenu(self); m.setStyleSheet(make_style())
        m.addAction("Modpack file (.zip)…", self.imp); m.addAction("From code…", self.import_code)
        m.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
    def import_code(self):
        from .panels import ImportCodeDialog
        use(self.THEME); d = ImportCodeDialog(self); d.setStyleSheet(make_style())
        if d.exec() and d.result_inst: self.sel = d.result_inst.name; self.reload(); self.say(f"Imported “{d.result_inst.name}” — use “Download missing” on the Mods tab.")
    # ---- groups
    def new_group(self):
        from PySide6.QtWidgets import QInputDialog
        use(self.THEME); n, ok = QInputDialog.getText(self, "New group", "Group name:")
        if ok and n.strip(): core.add_group(n); self.reload_list()
    def toggle_group(self, name):
        c = core._cfg(); col = set(c.get("collapsed_groups", [])); col ^= {name}; c["collapsed_groups"] = sorted(col); core.save_cfg(c); self.reload_list()
    def move_to_group(self, inst_name, group):
        i = self.get(inst_name); core.set_group(i, group); self.reload()
    def set_group(self, name):
        from PySide6.QtWidgets import QInputDialog
        i = self.get(name); use(self.THEME); items = ["(none)"] + core.all_groups()
        g, ok = QInputDialog.getItem(self, "Group", "Group (type a new name to create one):", items, items.index(i.group) if i.group in items else 0, True)
        if ok: core.set_group(i, "" if g.strip() in ("", "(none)") else g.strip()); self.reload()
    def group_menu(self, group, pos):
        from PySide6.QtWidgets import QMenu, QInputDialog
        use(self.THEME); m = QMenu(self); m.setStyleSheet(make_style())
        def ren():
            n, ok = QInputDialog.getText(self, "Rename group", "New name:", text=group)
            if ok and n.strip(): core.rename_group(group, n); self.reload_list()
        def dele():
            core.delete_group(group); self.reload()
        m.addAction("Rename group…", ren); m.addAction("Delete group (instances stay)", dele); m.exec(pos)
    def menu(self, name, pos):
        from PySide6.QtWidgets import QMenu
        use(self.THEME); m = QMenu(self); m.setStyleSheet(make_style())
        for t, f in [("Launch", self.play), ("Launch without mods", lambda n: self.play(n, vanilla=True)), ("Start dedicated server", self.play_server), ("Move to group…", self.set_group), ("Share code…", self.share), ("Copy", self.copy), ("Open folder", self.folder), ("Export modpack file", self.exp), ("Delete", self.delete)]:
            m.addAction(t, lambda f=f: f(name))
        m.exec(pos)
    def share(self, name=None):
        from .panels import ShareDialog
        i = self.target(name)
        if i: use(self.THEME); d = ShareDialog(i, self); d.setStyleSheet(make_style()); d.exec()
    # ---- left list
    def reload_list(self, *_):
        use(self.THEME); clear(self.lst); q = self.search.text().lower(); col = set(core._cfg().get("collapsed_groups", []))
        allins = self.instances(); ins = [i for i in allins if not q or q in i.name.lower()]; groups = core.all_groups()
        def add(i): self.lst.addWidget(InstBar(self, i, i.name == self.sel, i.name in self.procs))
        ung = [i for i in ins if not i.group]
        if groups and not q: self.lst.addWidget(GroupHead(self, "Ungrouped", len(ung), "Ungrouped" in col, ungrouped=True))
        if "Ungrouped" not in col or not groups or q:
            for i in ung: add(i)
        for g in groups:
            members = [i for i in ins if i.group == g]
            if q and not members: continue
            self.lst.addWidget(GroupHead(self, g, len(members), g in col))
            if g not in col:
                for i in members: add(i)
        if not allins:
            e = QLabel("No instances yet — press ＋"); e.setObjectName("muted"); e.setAlignment(Qt.AlignCenter); e.setStyleSheet("padding:30px"); self.lst.addWidget(e)
        self.lst.addStretch()
    # ---- right workspace
    def reload(self, *_):
        use(self.THEME); i = self.selected(); self.reload_list(); self.workspace(i)
    def cancel_dl(self):
        from .downloads import manager
        j = manager.job_for(self.sel)
        if j and j.active: manager.cancel(j)
    def update_dl(self):
        from .downloads import manager
        manager.tick(); self.dlstatus.refresh()
        for kind, job in manager.pop_events():
            self.say("Download cancelled" if job.state == "cancelled" else f"Download finished for {job.inst}" if job.state == "done" and not job.error else f"Download {job.state}: {job.error}" if job.error else f"Download {job.state}")
            self.refresh_mods()
        job = manager.job_for(self.sel) if self.sel else None
        self.dlbar.set_job(job); self.dlcancel.setVisible(bool(job and job.active)); self.dlfoot.setVisible(job is not None)
    def refresh_mods(self):
        if getattr(self, "mods_panel", None): self.mods_panel.refresh()
        self.reload_list()
    def renamed(self, name): self.sel = name; self.reload()
    def workspace(self, i):
        old = self.rsc.takeWidget()
        if old: old.hide(); old.deleteLater()
        host = QWidget(); v = QVBoxLayout(host); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); self.rsc.setWidget(host); self.mods_panel = None
        if not i:
            e = QLabel("Create your first instance with ＋"); e.setAlignment(Qt.AlignCenter); e.setStyleSheet("font-size:18px;padding:120px"); v.addWidget(e); return
        from .panels import BrowserPanel, ConflictsPanel, SettingsPanel, SavesPanel, OverridesPanel
        hero = gui.Banner(i.name, i.game, 250, image=i.image_path("background")); hero.scrim = True; hero.star_x = .88; hero.star_r = .30
        hl = QVBoxLayout(hero); hl.setContentsMargins(34, 20, 34, 22); hl.setSpacing(8); hl.addStretch()
        t = QLabel(i.name); t.setStyleSheet("font-size:38px;font-weight:800;background:transparent;color:white"); hl.addWidget(t)
        cr = QHBoxLayout(); cr.setSpacing(6)
        for tx, col in [(gname(i), gcol(i)), (f"{len(i.mods)} mods", "#d8d8e0"), ("Played " + fmt_time(i.playtime), "#d8d8e0")] + ([(f"▤ {i.group}", "#d8d8e0")] if i.group else []): cr.addWidget(chip(tx, col))
        cr.addStretch(); hl.addLayout(cr)
        ar = QHBoxLayout(); ar.setSpacing(8)
        p = btn("● Running" if i.name in self.procs else "▶   PLAY", "primary", lambda: self.play(i.name)); p.setStyleSheet("font-size:16px;font-weight:800;padding:13px 44px"); ar.addWidget(p)
        glass = "background:rgba(0,0,0,0.45);color:white;border:1px solid rgba(255,255,255,0.18);padding:11px 16px"
        b = btn("Share code", "ghost", lambda: self.share(i.name)); b.setStyleSheet(glass); ar.addWidget(b)
        b = btn("⋯", "ghost"); b.setStyleSheet(glass); b.clicked.connect(lambda _=False, bb=b: self.menu(i.name, bb.mapToGlobal(bb.rect().bottomLeft()))); ar.addWidget(b)
        ar.addStretch(); hl.addLayout(ar); v.addWidget(hero)
        # tabs
        tabs = QHBoxLayout(); tabs.setContentsMargins(34, 12, 34, 0); tabs.setSpacing(4); tb = []
        stack = QStackedWidget(); built = {}
        def build(k):
            if k in built: return
            if k == 0: w = ModsPanelRef(i, inner_scroll=False, with_settings=False); self.mods_panel = w
            elif k == 1: w = BrowserPanel(i, self.refresh_mods)
            elif k == 2: w = ConflictsPanel(i)
            elif k == 3: w = OverridesPanel(i)
            elif k == 4: w = SettingsPanel(i, self.reload, self.renamed)
            else: w = SavesPanel(i, self.play, self.play_server)
            built[k] = stack.addWidget(w)
        def show(k):
            self.tab = k; build(k); stack.setCurrentIndex(built[k])
            for n, b in enumerate(tb): b.setChecked(n == k)
        for k, name in enumerate(self.TABS):
            b = btn(name.replace("&", "&&"), "nav", lambda k=k: show(k)); b.setCheckable(True); b.setProperty("tabname", name)
            b.setStyleSheet(f"QPushButton{{padding:9px 16px;border-radius:8px;text-align:center}}QPushButton:checked{{background:{gui.CARD};border:none;border-bottom:2px solid {gui.ACCENT};border-radius:0px;color:{gui.TEXT}}}"); tb.append(b); tabs.addWidget(b)
        tabs.addStretch(); tw = QWidget(); tw.setLayout(tabs); v.addWidget(tw)
        sw = QVBoxLayout(); sw.setContentsMargins(34, 14, 34, 28); sw.addWidget(stack); sw.addStretch(); bw = QWidget(); bw.setLayout(sw); v.addWidget(bw, 1)
        build(0); show(min(self.tab, len(self.TABS) - 1)); self.update_dl()

def make(k=None):
    return WindowK()
