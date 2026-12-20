from .. import jobs
from ..registry import tool


@tool("Follow a long job such as transformer_import. Waits until it finishes or needs the user, or until wait_seconds have passed.", {
    "wait_seconds": {"type": "number", "minimum": 0, "maximum": 100, "description": "Default 60."},
}, main_thread=False, read_only=True)
def job_status(args):
    return jobs.wait(max(0, min(100, float(args.get("wait_seconds", 60)))))
