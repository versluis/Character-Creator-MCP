"""Transformer's dialog handling and the job runner, with a pretend Transformer."""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jays_cc_mcp import jobs
from jays_cc_mcp.transformer import run_import

OPTIONS = {"path": "a.fbx", "character_type": "G9 Female", "textures": "BASIC", "max_texture_size": "4096", "skip": [], "target": "CC5 HD"}


def dialog(kind, text=""):
    return {"kind": kind, "title": kind, "text": text, "buttons": ["OK"]}


class FakeUi:
    """Shows each step until it is answered; a number shows it that many looks."""

    def __init__(self, *steps, **kw):
        self.steps, self.log, self.bad = list(steps), [], kw.get("bad")
        self.on_other = kw.get("on_other", lambda: None)
        self.arrived = kw.get("arrived", True)

    def open_transformer(self, target):
        self.log.append("open " + target)

    def look(self):
        if not self.steps:
            return []
        step = self.steps[0]
        if isinstance(step, tuple):
            kind, looks = step
            if kind == "busy":
                self.steps[:1] = [(kind, looks - 1)] if looks > 1 else []
                raise TimeoutError
            self.steps[:1] = [(kind, looks - 1)] if looks > 1 else []
            if kind == "other":
                self.on_other()
            return [dialog(kind, "busy")]
        return [dialog("progress", "behind"), dialog(step)]

    def _answer(self, kind, value):
        self.log.append(kind)
        if kind == self.bad:
            raise ValueError("bad " + kind)
        self.steps.pop(0)
        return value

    def choose_file(self, path): return self._answer("file", path)
    def choose_character(self, name): return self._answer("character", name)
    def choose_textures(self, mode): return self._answer("textures", mode)
    def choose_items(self, size, skip, body): return self._answer("items", [size])
    def accept_warning(self): return self._answer("high_poly_warning", "accepted")
    def has_new_character(self): return self.arrived
    def cancel(self, kind): self.log.append("cancel " + kind)


class Import(unittest.TestCase):
    def run_steps(self, *steps, **kw):
        self.now = 0

        def clock():
            self.now += 0.5
            return self.now
        self.ui, self.job = FakeUi(*steps, **kw), jobs.Job("test")
        return run_import(self.ui, dict(OPTIONS, body=kw.get("body")), self.job, pause=0, clock=clock, limit=kw.get("limit", 600))

    def test_answers_every_dialog_once(self):
        report = self.run_steps("file", ("progress", 5), "character", "textures", ("progress", 2), "items", ("progress", 30))
        self.assertEqual(self.ui.log, ["open CC5 HD", "file", "character", "textures", "items"])
        self.assertEqual(report["items"], ["4096"])

    def test_unknown_dialog_waits_for_the_user_then_goes_on(self):
        states = []
        self.run_steps("file", "character", "textures", ("other", 4), "items", on_other=lambda: states.append(self.job.state))
        self.assertEqual(states, ["running"] + ["needs_user"] * 3)
        self.assertEqual((self.job.state, self.job.dialog), ("running", None))

    def test_high_poly_warning_is_the_users_unless_accepted(self):
        states = []
        steps = ("file", "textures", "items", ("high_poly_warning", 4))
        look = FakeUi.look

        def watch(ui):
            states.append(self.job.state)
            return look(ui)
        with mock.patch.object(FakeUi, "look", watch):
            self.run_steps(*steps)
            self.assertIn("needs_user", states)
            self.assertNotIn("high_poly_warning", self.ui.log)
            del states[:]
            report = self.run_steps("file", "textures", "items", "high_poly_warning", body={"accept_high_poly_warning": True})
        self.assertEqual(report["high_poly_warning"], "accepted")
        self.assertNotIn("needs_user", states)

    def test_wrong_character_type_cancels(self):
        with self.assertRaisesRegex(ValueError, "bad character"):
            self.run_steps("file", "character", bad="character")
        self.assertEqual(self.ui.log[-1], "cancel character")

    def test_closing_early_is_a_failure(self):
        with self.assertRaisesRegex(RuntimeError, "closed before"):
            self.run_steps("file", "character")

    def test_a_blocked_program_is_not_a_failure(self):
        self.run_steps("file", "textures", "items", ("busy", 50), ("progress", 3))
        self.assertEqual(self.job.state, "running")

    def test_no_character_is_a_failure(self):
        with self.assertRaisesRegex(RuntimeError, "no new character"):
            self.run_steps("file", "textures", "items", arrived=False)

    def test_gives_up_in_the_end(self):
        with self.assertRaises(TimeoutError):
            self.run_steps(("progress", 10 ** 6), limit=60)


class Jobs(unittest.TestCase):
    def test_one_at_a_time_and_results(self):
        gate = threading.Event()
        jobs.start("first", lambda job: gate.wait(5) and "fine")
        self.assertEqual(jobs.wait(0)["state"], "running")
        with self.assertRaisesRegex(RuntimeError, "first is still in progress"):
            jobs.start("second", lambda job: None)
        gate.set()
        self.assertEqual((jobs.wait(5)["state"], jobs.wait(0)["result"]), ("done", "fine"))

    def test_failure_is_reported(self):
        jobs.start("broken", lambda job: 1 / 0)
        self.assertIn("ZeroDivisionError", jobs.wait(5)["error"])


if __name__ == "__main__":
    unittest.main()
