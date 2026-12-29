import json
import os
import tempfile
import unittest
from unittest import mock

from maestro import updates


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "u.json")
        for p in (mock.patch.dict(os.environ, MAESTRO_UPDATES=self.file), mock.patch.object(updates, "__version__", "0.2.0")):
            p.start()
            self.addCleanup(p.stop)

    def test_only_when_asked_then_once_a_day(self):
        ask = mock.Mock(return_value="v0.10.0")
        self.assertEqual(updates.get(ask), {"version": "0.2.0", "auto": False, "latest": None, "failed": False, "newer": False})
        ask.assert_not_called()
        self.assertTrue(updates.check(ask)["newer"])
        updates.get(ask)
        self.assertEqual(ask.call_count, 1)
        updates.set_auto(True, ask)
        updates.get(ask)
        self.assertEqual(ask.call_count, 2)
        with open(self.file) as f:
            s = json.load(f)
        s["asked"] -= 90000
        with open(self.file, "w") as f:
            json.dump(s, f)
        updates.get(ask)
        self.assertEqual(ask.call_count, 3)

    def test_no_connection_is_not_an_error(self):
        updates.check(lambda: "0.2.0")
        s = updates.check(mock.Mock(side_effect=OSError("offline")))
        self.assertTrue(s["failed"] and not s["newer"] and s["latest"] == "0.2.0")
        self.assertTrue(updates.check(lambda: "<b>")["failed"])
