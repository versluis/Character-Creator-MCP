"""Runs work on Character Creator's main thread, where RLPy must be used."""
import queue
import threading

TIMEOUT = 120  # seconds; the bridge waits slightly longer


class _Job:
    def __init__(self, function):
        self.function = function
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.state = "queued"
        self.value = None
        self.error = None


class Dispatcher:
    def __init__(self):
        self._jobs = queue.Queue()
        self._busy = False

    def run(self, function, timeout=TIMEOUT):
        job = _Job(function)
        self._jobs.put(job)
        if not job.done.wait(timeout):
            with job.lock:
                if job.state == "queued":
                    job.state = "cancelled"
                    raise TimeoutError("Character Creator is busy (perhaps showing a dialog). The call was cancelled and did not run.")
            if not job.done.is_set():
                raise TimeoutError("Still running in Character Creator after %s s. Check the result before repeating the call." % timeout)
        if job.error is not None:
            raise job.error
        return job.value

    def pump(self):
        """Run one queued job. Called by a timer on the main thread."""
        # A dialog opened by a tool runs a nested event loop in which the timer
        # keeps firing; never start a second tool inside the first.
        if self._busy:
            return
        try:
            job = self._jobs.get_nowait()
        except queue.Empty:
            return
        with job.lock:
            if job.state == "cancelled":
                return
            job.state = "running"
        self._busy = True
        try:
            job.value = job.function()
        except Exception as error:
            job.error = error
        finally:
            self._busy = False
            job.done.set()
