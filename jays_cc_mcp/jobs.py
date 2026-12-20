"""One long-running job at a time, followed by polling.

A job runs on its own thread and asks the main thread for each small step, so
Character Creator's dialogs keep working and other tools can look on.
"""
import threading
import time

_current = None
_lock = threading.Lock()


class Job:
    def __init__(self, name):
        self.name = name
        self.started = time.time()
        self.seconds = None
        self.state = "running"  # running, needs_user, done or failed
        self.progress = ""
        self.dialog = None
        self.result = None
        self.error = None
        self.changed = threading.Event()  # set when the caller should look

    def need_user(self, dialog):
        if self.state != "needs_user" or self.dialog != dialog:
            self.state, self.dialog = "needs_user", dialog
            self.changed.set()

    def resume(self):
        self.state, self.dialog = "running", None
        self.changed.clear()

    def describe(self):
        report = {"job": self.name, "state": self.state, "seconds": round(self.seconds or time.time() - self.started, 1)}
        for key in ("progress", "dialog", "result", "error"):
            if getattr(self, key):
                report[key] = getattr(self, key)
        if self.state == "needs_user":
            report["note"] = "Ask the user to answer this dialog in Character Creator. The job then goes on by itself; follow it with job_status."
        elif self.state == "running":
            report["note"] = "Still working. Call job_status to follow it."
        return report


def start(name, function):
    """Run function(job) on a thread. Its return value becomes the result."""
    global _current
    with _lock:
        if _current and _current.state in ("running", "needs_user"):
            raise RuntimeError("%s is still in progress; see job_status" % _current.name)
        job = _current = Job(name)

    def work():
        try:
            job.result = function(job)
            job.state = "done"
        except Exception as error:
            job.error = "%s: %s" % (type(error).__name__, error)
            job.state = "failed"
        job.seconds, job.dialog, job.progress = time.time() - job.started, None, ""
        job.changed.set()

    threading.Thread(target=work, name=name, daemon=True).start()
    return job


def wait(seconds):
    """Describe the latest job once it needs attention, or after this long."""
    if _current is None:
        return {"state": "none"}
    _current.changed.wait(seconds)
    return _current.describe()
