"""Cross-chat admission while a direct QA designer has no coordinator job."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frostbolt import assist, project, qa
from frostbolt.store import Refused, Store
from frostbolt.workflow import Flow


class LocalFlow(Flow):
    def connect(self):
        self.core = self

    def call(self, verb, *args):
        if verb == "recover":
            return {"global_busy": False}  # no coordinator task before begin
        raise AssertionError(f"Unexpected coordinator call {verb}")


class DesignerSlot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fb-qa-slot-")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.db = Store(self.home)
        self.runner = Mock(advisory=True)
        self.runner.run.side_effect = self.interrupt
        self.create = self.enterContext(patch.object(project, "create", side_effect=lambda *_: dict(
            path=str(self.home), stamp={}, whole=False, excluded={}, media={}, fileBytes=0, newFiles=[], scope="fixture")))
        self.enterContext(patch.object(qa, "prepare", return_value=dict(features=[], sourceOnly=False)))
        self.request = "qa Check the private sample\nCopy from: /dummy/sample\nFiles: sample.py"
        self.send("owner", self.request)
        self.view, self.state = self.db.load("owner")
        self.assertTrue(self.state["startingQA"] and assist.unconfirmed(self.state["active"]))
        self.assertFalse(self.state.get("task"))
        self.assertEqual(self.view["choices"], ["recover"])
        self.create.reset_mock()
        self.runner.run.reset_mock()

    def interrupt(self, flow, assignment, worker):
        self.assertEqual(assignment["role"], "tests")
        flow.s["active"]["launched"] = True
        flow.attach(worker, "synthetic-designer", "fixture", "local")
        raise Refused("Fixture lost the terminal acknowledgement.")

    def send(self, session, text):
        return LocalFlow(self.home, session, self.runner).command(text)

    def test_other_chat_cannot_start_or_continue(self):
        for request in (self.request.replace("private sample", "another sample"), "start web Build a counter"):
            response = self.send("other", request)
            self.assertIn("designer", response)
            self.assertNotIn("private sample", response)
            self.assertEqual(self.db.load("other"), (None, None))
        prior = dict(self.view, id="another", phase="research", kind="change", choices=["continue", "stop"],
                     workers=[], attention="", paused=True)
        self.db.save("paused", prior, {"task": "existing"})
        self.assertIn("continue " + prior["code"], self.send("paused", "status"))
        with patch.object(Flow, "action") as action:
            for op in ("continue", "approve", "allow", "use-tree"):
                self.assertIn("designer", self.send("paused", op + " " + prior["code"]))
            action.assert_not_called()
            self.send("paused", "stop " + prior["code"])
            action.assert_called_once_with("stop", prior["code"], "")
        self.assertEqual(self.db.load("paused")[0], prior)
        self.create.assert_not_called()
        self.runner.run.assert_not_called()

    def test_status_and_explicit_recovery(self):
        recover = "recover " + self.view["code"]
        self.assertIn(recover, self.send("owner", "status"))
        with patch("frostbolt.workflow.os.kill", return_value=None):
            self.assertIn("original host", self.send("owner", recover))
        self.assertIn("designer", self.send("other", self.request))
        self.runner.run.assert_not_called()
        with patch("frostbolt.workflow.os.kill", side_effect=ProcessLookupError):
            self.send("owner", recover)
        closed, state = self.db.load("owner")
        self.assertEqual(closed["phase"], "closed")
        self.assertNotIn("active", state)
        self.runner.run.assert_not_called()
        self.send("other", self.request)
        self.runner.run.assert_called_once()

    def test_unlaunched_or_terminal_helpers_do_not_block(self):
        for launched, terminal in ((False, False), (True, True)):
            self.state["active"]["consult"].update(launched=launched, terminal=terminal)
            self.db.save("owner", self.view, self.state)
            with patch.object(Flow, "start", side_effect=Refused("Reached start")) as start:
                self.assertIn("Reached start", self.send("healthy", self.request))
                start.assert_called_once()

    def test_separate_profile_is_unaffected(self):
        other = self.home / "another-profile"
        other.mkdir()
        with patch.object(Flow, "start", side_effect=Refused("Reached start")) as start:
            self.assertIn("Reached start", LocalFlow(other, "other", self.runner).command(self.request))
            start.assert_called_once()


if __name__ == "__main__":
    result=unittest.main(verbosity=2,exit=False).result
    if not result.wasSuccessful():sys.exit(1)
    print("PASS · cross-chat QA exclusion, recovery, harmless slots and profile isolation")
