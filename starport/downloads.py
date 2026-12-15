"""Background Workshop download queue with real, size-based progress (no Qt)."""
import os, signal, subprocess, threading, time
from dataclasses import dataclass
from . import core

@dataclass
class ModDl:
    id: str
    title: str
    total: int = 0          # bytes (from Steam); 0 = unknown
    done: int = 0
    state: str = "queued"   # queued | downloading | done | failed

@dataclass
class Job:
    inst: str
    mods: list
    state: str = "queued"   # queued | preparing | running | done | error | cancelled
    error: str = ""
    finished: float = 0.0
    proc: object = None
    @property
    def active(self): return self.state in ("queued", "preparing", "running")
    @property
    def total(self): return sum(m.total for m in self.mods)                        # known sizes only
    @property
    def done(self): return sum(min(m.done, m.total) for m in self.mods if m.total)  # progress of known-size mods
    @property
    def bytes_done(self): return sum(m.done for m in self.mods)                    # everything on disk, incl. unknown sizes
    @property
    def fraction(self): return (self.done / self.total) if self.total else 0.0
    def downloading(self):
        """Mods being fetched right now. steamcmd works through the list in order, so while the
        job runs and nothing has bytes yet, the first unfinished mod counts as the current one."""
        cur = [m for m in self.mods if m.state == "downloading"]
        if not cur and self.state == "running":
            nxt = next((m for m in self.mods if m.state == "queued"), None)
            if nxt: cur = [nxt]
        return cur
    def counts(self):
        done = sum(m.state == "done" for m in self.mods); failed = sum(m.state == "failed" for m in self.mods)
        return done, failed, len(self.mods) - done - failed - len(self.downloading())

class Manager:
    def __init__(self):
        self.jobs: list[Job] = []; self.lock = threading.Lock(); self.rate = 0.0
        self._last_t = 0.0; self._last_b = 0; self._worker = None; self._events: list = []

    # ---- queue
    def queue(self, inst, mods) -> Job:
        """mods: Mod objects (workshop) that are missing. Returns the Job."""
        job = Job(inst=inst, mods=[ModDl(id=m.id, title=m.title) for m in mods])
        with self.lock:
            self.jobs.append(job)
            if self._worker is None:
                self._worker = threading.Thread(target=self._run, daemon=True); self._worker.start()
        return job

    def cancel(self, job: Job):
        if not job.active: return
        job.state = "cancelled"
        p = job.proc
        if p and p.poll() is None:
            try:
                if os.name == "posix": os.killpg(os.getpgid(p.pid), signal.SIGTERM)   # steamcmd.sh spawns the real binary
                else: p.terminate()
            except Exception: pass

    def job_for(self, inst, recent=45.0):
        """Newest job for an instance if it is active or finished within `recent` seconds."""
        for j in reversed(self.jobs):
            if j.inst == inst and (j.active or time.time() - j.finished < recent): return j
        return None

    @property
    def current(self):
        return next((j for j in self.jobs if j.state in ("preparing", "running")), None) or next((j for j in self.jobs if j.state == "queued"), None)

    def pop_events(self):
        with self.lock: ev, self._events = self._events, []
        return ev

    def _finish(self, job):
        job.finished = time.time()
        with self.lock: self._events.append(("finished", job))

    # ---- worker
    def _run(self):
        while True:
            with self.lock:
                job = next((j for j in self.jobs if j.state == "queued"), None)
                if job is None: self._worker = None; return          # decided under the lock: no lost wake-up
                job.state = "preparing"
            ids = [m.id for m in job.mods]
            try:
                det = core.item_details(ids)
                for m in job.mods:
                    if m.id in det: m.total = int(det[m.id].get("file_size") or 0)
            except Exception: pass
            if job.state == "cancelled": self._finish(job); continue
            logf = None
            try:
                args, user = core.steamcmd_command(ids)
                core.DATA.mkdir(parents=True, exist_ok=True); logf = open(core.DATA / "steamcmd.log", "w")
                kw = {"start_new_session": True} if os.name == "posix" else {}
                job.proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=core.steamcmd_env(user), **kw)
                if job.state == "cancelled": self.cancel_proc(job)
                else: job.state = "running"
                try: job.proc.wait(timeout=6 * 3600)
                except subprocess.TimeoutExpired: self.cancel_proc(job); raise RuntimeError("steamcmd timed out")
                logf.close(); logf = None
                if job.state == "cancelled": raise RuntimeError("cancelled")
                failed = core.steamcmd_analyze((core.DATA / "steamcmd.log").read_text(errors="replace"), ids, user)
                for m in job.mods:
                    m.state = "failed" if m.id in failed else "done"
                    if m.state == "done": m.done = m.total or core.workshop_bytes(m.id)
                job.state = "done"
                if failed: job.error = f"{len(failed)} item(s) could not be downloaded"
            except Exception as e:
                if job.state != "cancelled": job.state = "error"; job.error = str(e)
            finally:
                if logf: logf.close()
            self._finish(job)

    def cancel_proc(self, job):
        p = job.proc
        if p and p.poll() is None:
            try:
                if os.name == "posix": os.killpg(os.getpgid(p.pid), signal.SIGTERM)
                else: p.terminate()
            except Exception: pass

    # ---- progress (call from the GUI thread, ~2x per second)
    def tick(self):
        now = time.time(); tot = 0
        if self._last_t and now - self._last_t < 0.25: return       # several UI timers may call this
        for j in self.jobs:
            if j.state != "running": continue
            for m in j.mods:
                if core.workshop_pak(m.id) and core.workshop_bytes(m.id) >= (m.total or 1) * 0.999:
                    m.done = m.total or core.workshop_bytes(m.id); m.state = "done"
                else:
                    m.done = core.workshop_bytes(m.id); m.state = "downloading" if m.done else "queued"
            tot += j.done
        if self._last_t and now > self._last_t:
            inst = max(0.0, (tot - self._last_b) / (now - self._last_t))
            self.rate = inst if self.rate == 0 else 0.6 * self.rate + 0.4 * inst
        if not any(j.state == "running" for j in self.jobs): self.rate = 0.0
        self._last_t, self._last_b = now, tot

manager = Manager()

def fmt_bytes(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB": return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
