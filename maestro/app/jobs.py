"""Background work of the app: one render and one download at a time, with progress and cancel."""
from __future__ import annotations

import os
import threading
import time
import traceback
import uuid

from .. import api, i18n, sources
from ..i18n import T


class Busy(Exception):
    pass


class Job:
    def __init__(self, kind, title):
        self.id, self.kind, self.title = uuid.uuid4().hex, kind, title
        self.state = "running"               # running, done, failed, cancelled
        self.progress, self.result, self.error, self.lines = 0.0, None, None, []
        self.started, self.ended = time.monotonic(), None
        self.cancel = threading.Event()

    def data(self):
        return {"id": self.id, "kind": self.kind, "title": self.title, "state": self.state,
                "progress": round(self.progress, 3), "step": self.lines[-1].strip() if self.lines else "",
                "seconds": round((self.ended or time.monotonic()) - self.started, 1),
                "result": self.result, "error": self.error}


class Jobs:
    def __init__(self):
        self.jobs, self.lock = {}, threading.Lock()

    def get(self, job_id):
        return self.jobs.get(job_id)

    def active(self):
        return [j for j in list(self.jobs.values()) if j.state == "running"]

    def start(self, kind, title, work):
        """work(job) runs in a thread and returns the result."""
        with self.lock:
            if any(j.kind == kind for j in self.active()):
                raise Busy(T("another one is still running", "上一个还在进行中"))
            for old in sorted(self.jobs.values(), key=lambda j: j.started)[:-20]:
                if old.state != "running":
                    del self.jobs[old.id]
            job = Job(kind, title)
            self.jobs[job.id] = job
        language = i18n.lang()

        def run():
            i18n.set_lang(language)
            try:
                result = work(job)
                job.result, job.progress, state = result, 1.0, "done"
            except (api.Cancelled, sources.DownloadCancelled):
                state = "cancelled"
            except (ValueError, api.RenderError, sources.DownloadError) as e:
                job.error, state = str(e), "failed"
            except Exception as e:
                traceback.print_exc()
                job.error, state = f"{type(e).__name__}: {e}", "failed"
            job.ended = time.monotonic()
            job.state = state

        threading.Thread(target=run, daemon=True).start()
        return job

    def render(self, score, seed, takes, stems, loop=None):
        title = str(score.get("title") or "")[:200]

        def work(job):
            def progress(f):
                job.progress = f
            r = api.render(score, None, seed=seed, takes=takes, stems=stems, loop=loop, log=job.lines.append,
                           progress=progress, cancelled=job.cancel.is_set)
            return {"render": os.path.basename(r["output_dir"])}
        return self.start("render", title, work)

    def download(self, name):
        def work(job):
            def progress(f):
                job.progress = f
            return {"path": sources.fetch(name, log=job.lines.append, progress=progress,
                                          cancelled=job.cancel.is_set)}
        return self.start("download", name, work)
