import sys, time, threading, math, hashlib, shutil, uuid, subprocess
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, Signal, Slot, QObject, QPointF, QRectF
from PySide6.QtGui import QIcon, QColor, QPixmap, QPainter, QLinearGradient, QRadialGradient, QPolygonF, QPainterPath
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QScrollArea, QDialog, QComboBox, QFormLayout, QFileDialog, QMessageBox,
    QInputDialog, QMenu, QFrame, QDialogButtonBox, QSizePolicy, QProgressBar)
from . import core

THEMES = {
 "aurora": dict(BG="#0e1020", PANEL="#14172b", CARD="#1a1e36", LINE="#262b4a", TEXT="#e9ebf7", MUTED="#8b91b8", ACCENT="#7c6cff", ACCENT3="#a06bff", ACCENT2="#ff8a5c", GOOD="#4ade80", WARN="#fbbf24", FONT="'Inter','Noto Sans','Segoe UI',sans-serif", R=10, ONACC="#ffffff"),
}
BG = PANEL = CARD = LINE = TEXT = MUTED = ACCENT = ACCENT2 = ACCENT3 = GOOD = WARN = FONT = ONACC = ""; R = 10

def use(name):
    """Activate a palette (module globals read by style/inline code)."""
    globals().update(THEMES[name]); return name

def make_style():
    return STYLE_T()

def STYLE_T():
    return f"""
* {{ font-family: {FONT}; font-size:13px; color:{TEXT}; }}
QMainWindow, QDialog, #root {{ background:{BG}; }}
QToolTip {{ background:{CARD}; border:1px solid {LINE}; padding:4px; }}
#sidebar {{ background:{PANEL}; border-right:1px solid {LINE}; }}
#brand {{ font-size:19px; font-weight:800; letter-spacing:1px; }}
#h1 {{ font-size:26px; font-weight:800; }}
#muted {{ color:{MUTED}; }}
QPushButton#nav {{ text-align:left; padding:10px 14px; border:none; border-radius:{R}px; color:{MUTED}; background:transparent; font-weight:600; }}
QPushButton#nav:hover {{ background:{CARD}; color:{TEXT}; }}
QPushButton#nav:checked {{ background:{CARD}; color:{TEXT}; border-left:3px solid {ACCENT}; }}
QPushButton#primary {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {ACCENT},stop:1 {ACCENT3}); border:none; border-radius:{R}px; padding:10px 20px; font-weight:700; color:{ONACC}; }}
QPushButton#primary:hover {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {ACCENT3},stop:1 {ACCENT}); }}
QPushButton#ghost {{ background:{CARD}; border:1px solid {LINE}; border-radius:{R}px; padding:9px 16px; font-weight:600; }}
QPushButton#ghost:hover {{ border-color:{ACCENT}; }}
QPushButton#icon {{ background:rgba(0,0,0,0.35); border:none; border-radius:8px; padding:6px 10px; font-weight:700; }}
QPushButton#icon:hover {{ background:rgba(0,0,0,0.6); }}
QPushButton#danger:hover {{ border-color:#ff5c7a; color:#ff5c7a; }}
QLineEdit, QComboBox {{ background:{PANEL}; border:1px solid {LINE}; border-radius:{R}px; padding:9px 12px; selection-background-color:{ACCENT}; }}
QLineEdit:focus, QComboBox:focus {{ border-color:{ACCENT}; }}
QComboBox QAbstractItemView {{ background:{PANEL}; border:1px solid {LINE}; selection-background-color:{ACCENT}; }}
QScrollArea {{ border:none; background:transparent; }}
QScrollArea > QWidget > QWidget {{ background:transparent; }}
QScrollArea > QWidget {{ background:transparent; }}
QScrollBar:vertical {{ background:transparent; width:10px; }}
QScrollBar::handle:vertical {{ background:{LINE}; border-radius:5px; min-height:30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
#card {{ background:{CARD}; border:1px solid {LINE}; border-radius:{R+6}px; }}
#card:hover {{ border-color:{ACCENT}; }}
#row {{ background:{CARD}; border:1px solid {LINE}; border-radius:{R+2}px; }}
#chip {{ border-radius:8px; padding:2px 8px; font-size:11px; font-weight:700; }}
QMenu {{ background:{PANEL}; border:1px solid {LINE}; border-radius:10px; padding:6px; }}
QMenu::item {{ padding:8px 18px; border-radius:6px; }} QMenu::item:selected {{ background:{ACCENT}; color:{ONACC}; }}
QTableWidget {{ background:{PANEL}; border:1px solid {LINE}; gridline-color:{LINE}; selection-background-color:{ACCENT}; selection-color:{ONACC}; }}
QHeaderView::section {{ background:{CARD}; border:none; border-right:1px solid {LINE}; padding:6px; font-weight:700; }}
"""
use("aurora")

def hue_for(name):  return int(hashlib.md5(name.encode()).hexdigest()[:4], 16) % 360

def star_path(cx, cy, r, ri=None):
    ri = ri or r * 0.42; pts = []
    for k in range(10):
        rr = r if k % 2 == 0 else ri; a = -math.pi / 2 + k * math.pi / 5
        pts.append(QPointF(cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return QPolygonF(pts)

def star_icon(color="#f5c542", size=64):
    if color == "#f5c542" and (Path(__file__).parent / "icon_round.png").exists():          # the app logo; other colors stay procedural
        return QIcon(QPixmap(str(Path(__file__).parent / "icon_round.png")).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size); g.setColorAt(0, QColor("#2a2570")); g.setColorAt(1, QColor("#0e1020"))
    p.setBrush(g); p.setPen(Qt.NoPen); p.drawRoundedRect(2, 2, size - 4, size - 4, size // 4, size // 4)
    p.setBrush(QColor(color)); p.drawPolygon(star_path(size / 2, size / 2 + size * .02, size * .34)); p.end()
    return QIcon(pm)

class Banner(QWidget):
    """Procedural space banner, colored by instance name."""
    def __init__(self, name, game, h=96, full=False, image=None):
        super().__init__(); self.setFixedHeight(h); self.h = hue_for(name); self.name = name; self.full = full; self.star_x = .5; self.star_r = .30; self.scrim = False
        self.pm = QPixmap(str(image)) if image else None
        if self.pm is not None and self.pm.isNull(): self.pm = None
        self.os = game == "openstarbound"
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h if self.full else h + 20), 15, 15); p.setClipPath(path)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor.fromHsl(self.h, 150, 55)); g.setColorAt(1, QColor.fromHsl((self.h + 50) % 360, 160, 28))
        p.fillRect(self.rect(), g)
        r = QRadialGradient(w * .8, h * .1, w * .6); r.setColorAt(0, QColor(255, 255, 255, 70)); r.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), r)
        if self.pm:
            sc = self.pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(int((w - sc.width()) / 2), int((h - sc.height()) / 2), sc)
            if self.scrim:
                sg = QLinearGradient(0, h * .2, 0, h); sg.setColorAt(0, QColor(0, 0, 0, 0)); sg.setColorAt(1, QColor(0, 0, 0, 190)); p.fillRect(self.rect(), sg)
            return
        seed = int(hashlib.md5(self.name.encode()).hexdigest()[4:12], 16)
        p.setPen(Qt.NoPen)
        for k in range(26):
            seed = (seed * 1103515245 + 12345) & 0x7fffffff; x = seed % w
            seed = (seed * 1103515245 + 12345) & 0x7fffffff; y = seed % h
            p.setBrush(QColor(255, 255, 255, 60 + seed % 150)); p.drawEllipse(QPointF(x, y), 1 + (seed % 3) * .5, 1 + (seed % 3) * .5)
        p.setBrush(QColor(255, 255, 255, 235)); p.drawPolygon(star_path(w * self.star_x, h * .52, h * self.star_r))
        if self.scrim:
            sg = QLinearGradient(0, h * .25, 0, h); sg.setColorAt(0, QColor(0, 0, 0, 0)); sg.setColorAt(1, QColor(0, 0, 0, 175)); p.fillRect(self.rect(), sg)

class Switch(QWidget):
    toggled = Signal(bool)
    def __init__(self, on=True):
        super().__init__(); self.on = on; self.setFixedSize(40, 22); self.setCursor(Qt.PointingHandCursor)
    def mousePressEvent(self, _): self.on = not self.on; self.update(); self.toggled.emit(self.on)
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT) if self.on else QColor(LINE)); p.drawRoundedRect(0, 0, 40, 22, 11, 11)
        p.setBrush(QColor("white")); p.drawEllipse(QPointF(30 if self.on else 10, 11), 8, 8)

def chip(text, color):
    l = QLabel(text); l.setObjectName("chip")
    c = QColor(color); l.setStyleSheet(f"background:rgba({c.red()},{c.green()},{c.blue()},0.18);color:{color};")
    l.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed); return l

def fmt_time(sec):
    h = int(sec // 3600); m = int(sec % 3600 // 60)
    return f"{h}h {m}m" if h else (f"{m}m" if m else "—")

def inst_icon(i, size=32):
    """QPixmap for an instance: custom icon if set, else a colored star."""
    f = i.image_path("icon")
    if f:
        pm = QPixmap(str(f))
        if not pm.isNull():
            pm = pm.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            out = QPixmap(size, size); out.fill(Qt.transparent); p = QPainter(out); p.setRenderHint(QPainter.Antialiasing)
            path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, size, size), size * .22, size * .22); p.setClipPath(path)
            p.drawPixmap((size - pm.width()) // 2, (size - pm.height()) // 2, pm); p.end(); return out
    return star_icon(QColor.fromHsl(hue_for(i.name), 200, 150).name(), size).pixmap(size, size)

class Bus(QObject):
    done = Signal(object, object)   # callback, result/exception
    prog = Signal(str)              # progress text from worker threads
bus = Bus()
class _Receiver(QObject):
    @Slot(object, object)
    def deliver(self, cb, res):
        try: cb(res)
        except RuntimeError: pass      # widget was deleted while the background task ran
_receiver = None
_wired = False

def bg(fn, cb):
    """Run fn() in a thread; deliver cb(result_or_exception) on the GUI thread."""
    global _wired
    global _receiver
    if not _wired:                       # created lazily on the GUI thread so queued delivery lands there
        _receiver = _Receiver(); bus.done.connect(_receiver.deliver, Qt.QueuedConnection); _wired = True
    def run():
        try: r = fn()
        except Exception as e: r = e
        bus.done.emit(cb, r)
    threading.Thread(target=run, daemon=True).start()


def clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget(): it.widget().hide(); it.widget().deleteLater()
        elif it.layout(): clear(it.layout()); it.layout().deleteLater()

def hline():
    f = QFrame(); f.setFixedHeight(1); f.setStyleSheet(f"background:{LINE};"); return f

# ------------------------------------------------------------------ dialogs
class ModRow(QFrame):
    def __init__(self, inst, m, on_change, on_remove):
        super().__init__(); self.setObjectName("row"); self.m = m
        lay = QHBoxLayout(self); lay.setContentsMargins(14, 10, 14, 10); lay.setSpacing(12)
        sw = Switch(m.enabled); sw.toggled.connect(lambda v: (setattr(m, "enabled", v), inst.save(), on_change())); lay.addWidget(sw)
        col = QVBoxLayout(); col.setSpacing(0)
        t = QLabel(m.title); t.setStyleSheet("font-weight:700;font-size:14px;"); col.addWidget(t)
        info = inst.mod_info(m)
        parts = [("Workshop " + m.id) if m.source == "workshop" else ("Local · " + m.file)]
        if info.get("author"): parts.append(info["author"])
        if info.get("version"): parts.append("v" + info["version"])
        sub = QLabel("  ·  ".join(parts)); sub.setObjectName("muted"); col.addWidget(sub)
        lay.addLayout(col, 1)
        self.st = inst.mod_state(m)
        self.chip_box = QVBoxLayout(); self.chip_box.setContentsMargins(0, 0, 0, 0); lay.addLayout(self.chip_box)
        self.chip = None
        self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setTextVisible(False); self.bar.setFixedHeight(5); self.bar.hide()
        self.bar.setStyleSheet(f"QProgressBar{{background:{LINE};border:none;border-radius:2px}}QProgressBar::chunk{{background:{ACCENT};border-radius:2px}}")
        col.addWidget(self.bar)
        self.set_dl(None, 0.0)
        x = QPushButton("✕"); x.setObjectName("icon"); x.setCursor(Qt.PointingHandCursor); x.clicked.connect(lambda: on_remove(m)); lay.addWidget(x)

    def set_dl(self, state, frac):
        """state: None (idle), "downloading" or "queued" - only used for mods that are not on disk yet."""
        if self.st == "ok": text, color, bar = "READY", GOOD, False
        elif state == "downloading": text, color, bar = "DOWNLOADING", ACCENT, True
        elif state == "queued": text, color, bar = "QUEUED", MUTED, False
        else: text, color, bar = self.st.upper(), WARN, False
        if self.chip is None or self.chip.text() != text:
            if self.chip is not None: self.chip.deleteLater()
            self.chip = chip(text, color); self.chip_box.addWidget(self.chip)
        self.bar.setVisible(bar)
        if bar: self.bar.setValue(int(min(1.0, frac) * 1000))

class ModsPanel(QWidget):
    """Full mod toolkit for one instance (shown in the main window and in the Mods dialog)."""
    def __init__(self, inst: core.Instance, inner_scroll=True, parent=None, with_settings=True):
        super().__init__(parent); self.inst = inst; self.miss = 0; self.row_of = {}; self._dl_busy = False
        self._dl_timer = QTimer(self); self._dl_timer.timeout.connect(self.dl_tick); self._dl_timer.start(700)
        body = QVBoxLayout(self); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(12)
        bar = QHBoxLayout(); bar.setSpacing(8)
        self.search = QLineEdit(); self.search.setPlaceholderText("Filter mods…"); self.search.textChanged.connect(self.refresh); bar.addWidget(self.search, 1)
        for t, fn, o in [("＋ Workshop link", self.add_ws, "primary"), ("＋ .pak file", self.add_local, "ghost"),
                         ("⟳ Updates", self.updates, "ghost"), ("⇩ Download missing", self.download, "ghost")]:
            b = QPushButton(t); b.setObjectName(o); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn); bar.addWidget(b)
        bb = QPushButton("⋮"); bb.setObjectName("ghost"); bb.setToolTip("Enable / disable all mods"); bb.clicked.connect(lambda: self.bulk_menu(bb)); bar.addWidget(bb)
        body.addLayout(bar)
        host = QWidget(); self.rows = QVBoxLayout(host); self.rows.setSpacing(8); self.rows.setContentsMargins(0, 0, 6 if inner_scroll else 0, 0); self.rows.addStretch()
        if inner_scroll:
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(host); body.addWidget(sc, 1)
        else: body.addWidget(host)
        self.hint = QLabel(); self.hint.setObjectName("muted"); self.hint.setWordWrap(True); body.addWidget(self.hint)
        ar = QHBoxLayout(); ar.addWidget(QLabel("Game"))
        self.game = QComboBox(); self.game.setVisible(with_settings)
        for k, n in core.GAME_NAMES.items(): self.game.addItem(n + ("" if k in core.find_games() else " (not found)"), k)
        self.game.setCurrentIndex(max(0, list(core.GAME_NAMES).index(inst.game) if inst.game in core.GAME_NAMES else 0)); self.game.currentIndexChanged.connect(self._save_settings); ar.addWidget(self.game)
        ar.addWidget(QLabel("Launch args")); self.args = QLineEdit(inst.extra_args); self.args.editingFinished.connect(self._save_settings); ar.addWidget(self.args, 1)
        ob = QPushButton("Open folder"); ob.setObjectName("ghost"); ob.clicked.connect(lambda: self._open(inst.dir)); ar.addWidget(ob)
        if with_settings: body.addLayout(ar)
        else:
            for w in (self.game, self.args, ob): w.hide()
        self.refresh()

    def _open(self, p): core.pf.open_path(p)

    def _save_settings(self, *_):
        self.inst.game = self.game.currentData(); self.inst.extra_args = self.args.text(); self.inst.save()

    def refresh(self, *_):
        while self.rows.count() > 1:
            w = self.rows.takeAt(0).widget()
            if w: w.hide(); w.deleteLater()
        q = self.search.text().lower(); self.miss = 0; self.row_of = {}
        for m in self.inst.mods:
            if self.inst.mod_state(m) != "ok": self.miss += 1
            if q and q not in m.title.lower(): continue
            row = ModRow(self.inst, m, self.update_hint, self.remove); self.row_of[id(m)] = row
            self.rows.insertWidget(self.rows.count() - 1, row)
        if not self.inst.mods:
            e = QLabel("No mods yet.\nPaste a Workshop item or collection link to add mods."); e.setAlignment(Qt.AlignCenter); e.setObjectName("muted"); e.setStyleSheet("padding:24px")
            self.rows.insertWidget(0, e)
        self.update_hint()

    def dl_tick(self):
        """Mirror the running download onto the mod rows (Downloading + bar / Queued)."""
        from .downloads import manager
        job = manager.job_for(self.inst.name, recent=0)
        if job is None or not job.active:
            if self._dl_busy: self._dl_busy = False; self.refresh()
            return
        self._dl_busy = True; manager.tick()
        cur = {m.id: m for m in job.downloading()}; waiting = {m.id: m for m in job.mods if m.state in ("queued", "downloading")}
        for m in self.inst.mods:
            row = self.row_of.get(id(m))
            if row is None or m.source != "workshop" or row.st == "ok": continue
            d = cur.get(m.id)
            if d: row.set_dl("downloading", (d.done / d.total) if d.total else 0.0)
            elif m.id in waiting: row.set_dl("queued", 0.0)
            elif core.workshop_pak(m.id): row.st = "ok"; row.set_dl(None, 0.0)
            else: row.set_dl(None, 0.0)

    def update_hint(self):
        on = sum(m.enabled for m in self.inst.mods)
        self.hint.setText(f"{on}/{len(self.inst.mods)} mods enabled." + (f"  {self.miss} not downloaded yet — use “Download missing” or subscribe in Steam (picked up automatically)." if self.miss else ""))

    def remove(self, m):
        self.inst.mods = [x for x in self.inst.mods if x is not m]; self.inst.save(); self.refresh()

    def add_ws(self):
        t, ok = QInputDialog.getText(self, "Add from Workshop", "Item or collection URL / id:")
        if not ok or not t.strip(): return
        self.hint.setText("Resolving…")
        def done(r):
            if isinstance(r, Exception): QMessageBox.warning(self, "Workshop", str(r)); self.refresh(); return
            n = core.add_workshop(self.inst, r); self.refresh(); self.hint.setText(f"Added {n} mod(s). " + self.hint.text())
        bg(lambda: core.resolve_workshop(t), done)

    def add_local(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Mod files", str(Path.home()), "Starbound mods (*.pak)")
        for f in fs: core.add_local(self.inst, Path(f))
        self.refresh()

    def bulk_menu(self, anchor):
        m = QMenu(self); m.setStyleSheet(make_style())
        m.addAction("Enable all", lambda: self.bulk(True)); m.addAction("Disable all", lambda: self.bulk(False))
        m.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
    def bulk(self, state):
        for mod in self.inst.mods: mod.enabled = state
        self.inst.save(); self.refresh()
    def updates(self):
        self.hint.setText("Checking…")
        def done(r):
            if isinstance(r, Exception): self.hint.setText(str(r)); return
            self.refresh(); self.hint.setText("Updated on Workshop: " + ", ".join(m.title for m in r) if r else "Everything is up to date.")
        bg(lambda: core.check_updates(self.inst), done)

    def download(self):
        ids = [m.id for m in self.inst.mods if m.source == "workshop" and not core.workshop_pak(m.id)]
        if not ids: self.hint.setText("Nothing to download."); return
        if core.steamcmd_path():
            from .downloads import manager
            miss = [m for m in self.inst.mods if m.source == "workshop" and not core.workshop_pak(m.id)]
            job = manager.job_for(self.inst.name, recent=0)
            if job is None: job = manager.queue(self.inst.name, miss)
            self.hint.setText(f"Downloading {len(miss)} mod(s)…")
            def poll():
                try:
                    manager.tick()                    # throttled
                    if job.active:
                        self.hint.setText(f"Downloading… {job.fraction * 100:.0f}%"); QTimer.singleShot(800, poll); return
                    self.refresh()
                    self.hint.setText(("Download cancelled. " if job.state == "cancelled" else f"steamcmd failed: {job.error}" if job.state == "error" else f"{job.error}. " if job.error else "Download finished. ") + self.hint.text())
                except RuntimeError: pass             # panel was deleted (instance switched)
            QTimer.singleShot(800, poll)
        elif QMessageBox.question(self, "Subscribe in Steam", f"steamcmd isn't configured. Open {len(ids)} Workshop page(s) in Steam to subscribe?") == QMessageBox.Yes:
            for n, i in enumerate(ids): QTimer.singleShot(n * 600, lambda i=i: core.open_in_steam(i))

class InstanceDialog(QDialog):
    def __init__(self, inst: core.Instance, parent=None):
        super().__init__(parent); self.inst = inst; self.setWindowTitle(inst.name); self.resize(860, 640)
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        root.addWidget(Banner(inst.name, inst.game, 110))
        body = QVBoxLayout(); body.setContentsMargins(24, 16, 24, 20); body.setSpacing(12); root.addLayout(body)
        title = QLabel(inst.name); title.setObjectName("h1"); body.addWidget(title)
        body.addWidget(ModsPanel(inst), 1)
        cl = QPushButton("Done"); cl.setObjectName("primary"); cl.clicked.connect(self.accept); row = QHBoxLayout(); row.addStretch(); row.addWidget(cl); body.addLayout(row)

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("Settings"); self.resize(640, 360)
        c = core._cfg(); f = QFormLayout(self); f.setContentsMargins(24, 24, 24, 24); f.setSpacing(12); self.e = {}
        for k, label, ph in [("starbound_path", "Starbound folder", "auto: Steam library"),
                             ("openstarbound_path", "OpenStarbound folder", "auto: ~/Games/Starbound"),
                             ("steamcmd", "steamcmd path", "optional, for downloads without Steam"),
                             ("steam_user", "Steam user", "empty = anonymous"),
                             ("nexus_key", "Nexus API key", "free: nexusmods.com → Settings → API Access → Personal API key")]:
            le = QLineEdit(c.get(k, "")); le.setPlaceholderText(ph); self.e[k] = le; f.addRow(label, le)
        found = core.find_games(); d = QLabel("Detected: " + (", ".join(f"{core.GAME_NAMES[k]}" for k in found) or "nothing")); d.setObjectName("muted"); f.addRow(d)
        ib = QPushButton("Install / update OpenStarbound…"); ib.setObjectName("ghost"); ib.clicked.connect(self.install_osb); f.addRow(ib)
        sb = QPushButton("Install steamcmd (official Valve download)…"); sb.setObjectName("ghost"); sb.clicked.connect(self.install_steamcmd); f.addRow(sb)
        nb = QPushButton("Handle Nexus “Slow download” links (nxm://) with Starport"); nb.setObjectName("ghost"); nb.clicked.connect(self.reg_nxm); f.addRow(nb)
        self.msg = QLabel(); self.msg.setObjectName("muted"); self.msg.setWordWrap(True); f.addRow(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); bb.accepted.connect(self.save); bb.rejected.connect(self.reject); f.addRow(bb)
    def reg_nxm(self):
        if not core.pf.WIN and not core.pf.MAC:
            try: cur = subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/nxm"], capture_output=True, text=True, timeout=10).stdout.strip()
            except Exception: cur = ""
            if cur and cur != "starport-nxm.desktop" and QMessageBox.question(self, "Nexus links",
                    f"Nexus links (nxm://) are currently handled by “{cur}”.\nReplace it with Starport?") != QMessageBox.Yes: return
        try: self.msg.setText(core.pf.register_nxm(launcher_cmd() + ["--nxm"]))
        except Exception as e: self.msg.setText(f"Failed: {e}")
    def install_osb(self):
        from .panels import InstallDialog
        d = InstallDialog(self); d.setStyleSheet(self.styleSheet()); d.exec()
    def install_steamcmd(self):
        self.msg.setText("Downloading steamcmd…")
        def done(r): self.msg.setText(f"Failed: {r}" if isinstance(r, Exception) else f"Installed: {r}"); self.e["steamcmd"].setText("" if isinstance(r, Exception) else str(r))
        from . import sources
        bg(lambda: sources.install_steamcmd(core.DATA / "steamcmd"), done)
    def save(self):
        c = core._cfg(); c.update({k: e.text().strip() for k, e in self.e.items()}); core.save_cfg(c); self.accept()

class NewDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("New instance"); self.resize(480, 260)
        f = QFormLayout(self); f.setContentsMargins(24, 24, 24, 24); f.setSpacing(12)
        self.name = QLineEdit(); self.name.setPlaceholderText("My modded run"); self.game = QComboBox(); self.ws = QLineEdit()
        self.ws.setPlaceholderText("optional: Workshop collection URL / id")
        for k, n in core.GAME_NAMES.items(): self.game.addItem(n + ("" if k in core.find_games() else " (not found)"), k)
        f.addRow("Name", self.name); f.addRow("Game", self.game); f.addRow("Collection", self.ws)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

# ------------------------------------------------------------------ shared app logic
class ApplyDialog(QDialog):
    """Small frameless popup shown while the mods are shadow-linked into the instance."""
    def __init__(self, parent, name):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True); self.t0 = time.time(); self.setFixedSize(360, 120)
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18)
        self.h = QLabel("Applying mods…"); self.h.setStyleSheet("font-size:15px;font-weight:700;")
        self.sub = QLabel(name); self.sub.setObjectName("muted")
        self.bar = QProgressBar(); self.bar.setTextVisible(False); self.bar.setFixedHeight(6); self.bar.setRange(0, 0)
        for w in (self.h, self.sub, self.bar): v.addWidget(w)
        self.setStyleSheet("QDialog{border:1px solid rgba(255,255,255,40);border-radius:12px;}")
        bus.prog.connect(self.on_prog)
        if parent: self.move(parent.geometry().center() - self.rect().center())
    def on_prog(self, t):
        if not t.startswith("@"): return
        try: nums, nm = t[1:].split("|", 1); n, tot = map(int, nums.split("/"))
        except ValueError: return
        self.bar.setRange(0, max(tot, 1)); self.bar.setValue(n); self.sub.setText(f"{n}/{tot}  {nm}")
    def finish(self, cb):
        """Keep the popup up briefly so it never just flashes, then continue."""
        left = max(0, 600 - int((time.time() - self.t0) * 1000))
        self.bar.setRange(0, 1); self.bar.setValue(1)
        QTimer.singleShot(left, cb)
    def closeEvent(self, e):
        try: bus.prog.disconnect(self.on_prog)
        except Exception: pass
        super().closeEvent(e)

class Base(QMainWindow):
    THEME = "aurora"
    def __init__(self):
        super().__init__(); use(self.THEME); self.setStyleSheet(make_style())
        self.setWindowTitle("Starport"); self.resize(1100, 700); self.setWindowIcon(star_icon()); self.procs = {}; self.setAcceptDrops(True)
        self.setStatusBar(None); self.toast = QLabel(); self.toast.setObjectName("muted")
        t = QTimer(self); t.timeout.connect(self.poll); t.start(2000)
        self.sel = None
    def say(self, t): self.toast.setText(t); QTimer.singleShot(6000, lambda: self.toast.setText(""))
    def instances(self): return core.list_instances()
    def get(self, name): return core.Instance.load(core.INSTANCES / core.safe(name))
    def target(self, name=None):
        n = name or self.sel
        if not n: self.say("Select an instance first."); return None
        return self.get(n)
    def new(self):
        use(self.THEME); d = NewDialog(self); d.setStyleSheet(make_style())
        if not d.exec() or not d.name.text().strip(): return
        try: inst = core.create_instance(d.name.text().strip(), d.game.currentData())
        except ValueError as e: QMessageBox.warning(self, "Error", str(e)); return
        self.sel = inst.name; self.reload()
        if d.ws.text().strip():
            self.say("Resolving collection…")
            def done(r):
                if isinstance(r, Exception): QMessageBox.warning(self, "Workshop", str(r))
                else: core.add_workshop(inst, r); self.say(f"Added {len(r)} mods.")
                self.reload()
            coll = d.ws.text(); bg(lambda: core.resolve_workshop(coll), done)
    def play_server(self, name=None): self.play(name, server=True)
    def _release(self, i, key):
        """Remove the shadow links, unless the client or server of this instance is still running."""
        busy = set(self.procs) | set(getattr(self, "preparing", set()))
        if not any(k.removesuffix("#server") == i.name for k in busy if k != key): i.unsync()
    def play(self, name=None, vanilla=False, server=False):
        i = self.target(name)
        if not i: return
        if vanilla and QMessageBox.question(self, "Play without mods", "Launch the base game with NO mods?\n\nSaves/characters are shared with this instance, so use a throwaway character or back up first.") != QMessageBox.Yes: return
        key = i.name + ("#server" if server else "")
        if key in self.procs or key in getattr(self, "preparing", set()): self.say("Already running."); return
        try: issues = [] if vanilla else i.dependency_issues()
        except Exception: issues = []
        if issues:
            r = QMessageBox.warning(self, "Missing dependencies", "Some mods need other mods:\n\n• " + "\n• ".join(issues[:12]) + ("\n…" if len(issues) > 12 else "") + "\n\nLaunch anyway?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes: return
        self.preparing = getattr(self, "preparing", set())
        reuse = any(k.removesuffix("#server") == i.name for k in set(self.procs) | self.preparing)     # client/server already has the mods applied
        if vanilla and reuse: self.say("Close this instance's running game/server before launching without mods."); return
        self.preparing.add(key)
        use(self.THEME); dlg = ApplyDialog(self, i.name); dlg.setStyleSheet(make_style()); dlg.show()
        def work():
            def prog(n, tot, name_): bus.prog.emit(f"@{n}/{tot}|{name_}")
            return i.prepare(prog, vanilla, server, reuse)
        def ready(boot):
            def go():
                self.preparing.discard(key); dlg.close()
                if isinstance(boot, Exception):
                    try: self._release(i, key)
                    except Exception: pass
                    QMessageBox.warning(self, "Launch failed", str(boot)); return
                try: self.procs[key] = ((i.start_server(boot) if server else i.start(boot)), time.time())
                except Exception as e:
                    self._release(i, key); QMessageBox.warning(self, "Launch failed", str(e)); return
                self.say(f"{'Server started: ' if server else 'Launched '}{i.name}"); self.reload()
            dlg.finish(go)
        bg(work, ready)
    # ---- adding mods by drag & drop / Nexus nxm links
    def add_files(self, paths):
        i = self.target()
        if not i: self.say("Select an instance first, then drop the mod on the window."); return
        paths = [Path(p) for p in paths]
        self.say(f"Adding {len(paths)} item(s) to {i.name}…")
        def work():
            n = 0
            for p in paths:
                core.add_local(i, p); n += 1
            return n
        def done(r):
            if isinstance(r, Exception): QMessageBox.warning(self, "Couldn't add", str(r))
            else: self.say(f"Added {r} item(s) to {i.name} (stored in the shared library).")
            self.reload()
        bg(work, done)
    def handle_nxm(self, url):
        from . import sources
        nx = sources.parse_nxm(url); i = self.target()
        if not nx: self.say("Unrecognized Nexus link."); return
        if not i: QMessageBox.information(self, "Nexus", "Select an instance first, then click the Nexus download again."); return
        key = core._cfg().get("nexus_key", "")
        if not key: QMessageBox.information(self, "Nexus", "Add your Nexus API key in Settings first."); return
        self.say(f"Downloading from Nexus into {i.name}…")
        def work():
            u = sources.nexus_link(key, *nx)
            return [core.add_local(i, p, move=True) for p in sources.fetch_paks(u, core.tmp_dir() / uuid.uuid4().hex[:8])]
        def done(r):
            if isinstance(r, Exception): QMessageBox.warning(self, "Nexus download failed", str(r))
            else: self.say(f"Installed from Nexus into {i.name}.")
            self.reload()
        bg(work, done)
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()): e.acceptProposedAction()
    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self, e):
        fs = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if fs: e.acceptProposedAction(); self.add_files(fs)
    def library(self):
        from .panels import LibraryDialog
        use(self.THEME); d = LibraryDialog(self, self.target()); d.setStyleSheet(make_style()); d.exec(); self.reload()
    def edit(self, name=None):
        i = self.target(name)
        if i:
            use(self.THEME); d = InstanceDialog(i, self); d.setStyleSheet(make_style()); d.exec(); self.reload()
    def poll(self):
        for n, (p, t0) in list(self.procs.items()):
            if p.poll() is not None:
                del self.procs[n]
                base = n.removesuffix("#server")
                try:
                    i = self.get(base)
                    if n == base: i.playtime += time.time() - t0; i.save()
                    self._release(i, n)
                except Exception: pass
                msg = f"{base}{' server' if n != base else ''} exited" + (f" with code {p.returncode} (see launcher.log)" if p.returncode else "")
                self.say(msg); self.reload()
                if shutil.which("notify-send"):
                    try: subprocess.Popen(["notify-send", "-a", "Starport", "-i", "starport", "Starport", msg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except OSError: pass
    def copy(self, name=None):
        i = self.target(name)
        if not i: return
        n, ok = QInputDialog.getText(self, "Copy", "New name:", text=i.name + " copy")
        if ok and n.strip():
            saves = QMessageBox.question(self, "Copy", "Copy saves/characters too?") == QMessageBox.Yes
            try: core.copy_instance(i, n.strip(), saves)
            except ValueError as e: QMessageBox.warning(self, "Error", str(e))
            self.reload()
    def delete(self, name=None):
        i = self.target(name)
        if i and QMessageBox.question(self, "Delete", f"Delete “{i.name}” including its saves?") == QMessageBox.Yes:
            core.delete_instance(i); self.sel = None; self.reload()
    def folder(self, name=None):
        i = self.target(name)
        if i:
            core.pf.open_path(i.dir)
    def exp(self, name=None):
        i = self.target(name)
        if not i: return
        f, _ = QFileDialog.getSaveFileName(self, "Export modpack", str(Path.home() / f"{i.name}.sbpack.zip"), "Modpack (*.zip)")
        if f:
            b = QMessageBox.question(self, "Export", "Bundle Workshop mod files into the pack too?\n(Larger, but works without Steam.)") == QMessageBox.Yes
            core.export_pack(i, Path(f), b); self.say(f"Exported {f}")
    def imp(self):
        f, _ = QFileDialog.getOpenFileName(self, "Import modpack", str(Path.home()), "Modpack (*.zip)")
        if f:
            try: core.import_pack(Path(f))
            except Exception as e: QMessageBox.warning(self, "Import failed", str(e))
            self.reload()
    def settings(self):
        use(self.THEME); d = SettingsDialog(self); d.setStyleSheet(make_style()); d.exec()
    def menu(self, name, pos):
        use(self.THEME); m = QMenu(self); m.setStyleSheet(make_style())
        for t, f in [("Launch", self.play), ("Edit mods…", self.edit), ("Copy", self.copy), ("Open folder", self.folder),
                     ("Export modpack", self.exp), ("Delete", self.delete)]:
            m.addAction(t, lambda f=f: f(name))
        m.exec(pos)

IPC_NAME = "starport-ipc"

def launcher_cmd() -> list[str]:
    exe = shutil.which("starport")
    return [exe] if exe else [sys.executable, "-m", "starport"]

def main():
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    nxm = None
    for a in sys.argv[1:]:
        if a.startswith("nxm://"): nxm = a
    if nxm:                                   # started by a browser click on Nexus: hand over to the running app if there is one
        sock = QLocalSocket(); sock.connectToServer(IPC_NAME)
        if sock.waitForConnected(800):
            sock.write(nxm.encode()); sock.waitForBytesWritten(800); sock.disconnectFromServer(); return
    app = QApplication(sys.argv); app.setApplicationName("starport"); app.setDesktopFileName("starport")
    from . import uis
    core.recover_bisect(); w = uis.make(); w.show()
    server = QLocalServer(); server.setSocketOptions(QLocalServer.UserAccessOption)
    probe = QLocalSocket(); probe.connectToServer(IPC_NAME)
    if not probe.waitForConnected(200): QLocalServer.removeServer(IPC_NAME)       # stale socket only; never steal from a running app
    probe.abort()
    def incoming():
        c = server.nextPendingConnection()
        def rd():
            url = bytes(c.read(4096)).decode(errors="ignore").strip()
            if url.startswith("nxm://") and len(url) < 2000 and hasattr(w, "handle_nxm"): w.raise_(); w.activateWindow(); w.handle_nxm(url)
        c.readyRead.connect(rd)
    if server.listen(IPC_NAME): server.newConnection.connect(incoming)
    if nxm and hasattr(w, "handle_nxm"): QTimer.singleShot(300, lambda: w.handle_nxm(nxm))
    sys.exit(app.exec())
