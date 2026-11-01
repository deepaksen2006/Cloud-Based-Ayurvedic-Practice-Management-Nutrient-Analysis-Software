"""No real ADB/service calls: verify route ownership and refusal cases."""
import unittest
from types import SimpleNamespace
import watch_document_demo_reverse as watcher


class DocumentRouteTests(unittest.TestCase):
    def runner(self, mapping='', stamp='123', device='device'):
        calls = []
        def run(args, **kwargs):
            calls.append(args)
            if args[0] == watcher.PS: out = stamp
            elif args[-1] == 'get-state': out = device
            elif args[-2:] == ['reverse', '--list']:
                out = 'UsbFfs tcp:8766 tcp:8766' if any(c[-3:] == ['reverse','tcp:8766','tcp:8766'] for c in calls[:-1]) else mapping
            else: out = '8766'
            return SimpleNamespace(returncode=0, stdout=out)
        return run, calls

    def test_only_owned_document_port_is_restored(self):
        run, calls = self.runner()
        self.assertEqual('restored', watcher.repair_once('6dea27cd', 8766, 12368, '123', run))
        self.assertEqual(['reverse','tcp:8766','tcp:8766'], calls[-2][-3:])
        self.assertFalse(any('8765' in arg or 'tcp:8000' == arg for call in calls for arg in call))

    def test_backend_replacement_is_never_forwarded(self):
        run, calls = self.runner(stamp='456')
        self.assertEqual('backend_changed_or_unavailable', watcher.repair_once('6dea27cd',8766,12368,'123',run))
        self.assertEqual(3,len(calls))

    def test_existing_and_conflicting_rules_are_not_changed(self):
        for mapping, expected in [('UsbFfs tcp:8766 tcp:8766','ready'),('UsbFfs tcp:8766 tcp:9000','conflict')]:
            run,calls=self.runner(mapping=mapping)
            self.assertEqual(expected,watcher.repair_once('6dea27cd',8766,12368,'123',run))
            self.assertEqual(2,len(calls))

    def test_locked_out_device_is_not_modified(self):
        run,calls=self.runner(device='unauthorized')
        self.assertEqual('device_unavailable',watcher.repair_once('6dea27cd',8766,12368,'123',run))
        self.assertEqual(1,len(calls))

    def test_invalid_or_internal_service_targets_are_rejected(self):
        for port in [5432,8000,8001,8765,0]:
            with self.assertRaises(ValueError): watcher.backend_stamp(port,12368)
        with self.assertRaises(ValueError): watcher.repair_once('bad;command',8766,12368,'123')


if __name__ == '__main__': unittest.main()
