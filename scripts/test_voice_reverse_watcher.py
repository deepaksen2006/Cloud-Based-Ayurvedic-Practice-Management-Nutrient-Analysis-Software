"""Model/device-free route recovery tests; never contact ADB or a real server."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import watch_voice_reverse as watcher


class ReverseWatcherTests(unittest.TestCase):
    def runner(self, *, connected=True, mapping="", backend="13604", restoration_ok=True):
        calls = []
        def run(args, **kwargs):
            calls.append(args)
            if args[0] == watcher.POWERSHELL: output, code = backend, 0
            elif args[-1] == "get-state": output, code = ("device", 0) if connected else ("unauthorized", 1)
            elif args[-2:] == ["reverse", "--list"]:
                output, code = ("UsbFfs tcp:8000 tcp:8000" if any(c[-3:] == ["reverse","tcp:8000","tcp:8000"] for c in calls[:-1]) and restoration_ok else mapping), 0
            else: output, code = "8000", 0 if restoration_ok else 1
            return SimpleNamespace(stdout=output, returncode=code)
        return run, calls

    def test_existing_correct_mapping_is_reused(self):
        run,calls=self.runner(mapping="UsbFfs tcp:8000 tcp:8000")
        self.assertEqual("ready",watcher.repair_once("6dea27cd",13604,run))
        self.assertEqual(2,len(calls))

    def test_missing_mapping_restored_only_after_backend_guard(self):
        run,calls=self.runner()
        self.assertEqual("restored",watcher.repair_once("6dea27cd",13604,run))
        self.assertEqual(["reverse","tcp:8000","tcp:8000"],calls[-2][-3:])
        self.assertFalse(any("8765" in arg for c in calls for arg in c))

    def test_changed_backend_is_never_mapped(self):
        run,calls=self.runner(backend="999")
        self.assertEqual("backend_changed_or_unavailable",watcher.repair_once("6dea27cd",13604,run))
        self.assertFalse(any(c[-3:]==["reverse","tcp:8000","tcp:8000"] for c in calls))

    def test_unauthorized_device_and_conflicting_mapping_are_preserved(self):
        run,calls=self.runner(connected=False)
        self.assertEqual("device_unavailable",watcher.repair_once("6dea27cd",13604,run));self.assertEqual(1,len(calls))
        run,calls=self.runner(mapping="UsbFfs tcp:8000 tcp:9000")
        self.assertEqual("conflict",watcher.repair_once("6dea27cd",13604,run));self.assertEqual(2,len(calls))

    def test_failed_restore_is_reported_and_inputs_are_bounded(self):
        run,calls=self.runner(restoration_ok=False)
        self.assertEqual("restore_failed",watcher.repair_once("6dea27cd",13604,run))
        with self.assertRaises(ValueError):watcher.repair_once("bad;command",13604,run)
        with self.assertRaises(ValueError):watcher.repair_once("6dea27cd",0,run)

    def test_import_does_not_invoke_processes(self):
        import importlib
        with patch("subprocess.run",side_effect=AssertionError("Import must be passive")):
            importlib.reload(watcher)


if __name__ == "__main__":
    unittest.main()
