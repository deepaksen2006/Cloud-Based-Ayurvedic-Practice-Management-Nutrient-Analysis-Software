"""Runtime regressions; no live DB/models. One Windows test owns a disposable child."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import threading
import time
from unittest.mock import Mock, patch

import local_vedamrit as runtime
from test_local_medical_documents import ReadinessServer


class RuntimeTests(unittest.TestCase):
    def args(self):
        return SimpleNamespace(root=Path('D:/VedAmrit'), ocr_root=Path('C:/OCR'), voice_root=Path('D:/voice'),
            connection_mode='usb', lan_address='', serial='synthetic-device', adb='synthetic-adb.exe')

    def settings(self):
        return SimpleNamespace(VEDOCR_SERVICE_TOKEN='synthetic-ocr-' + 'x'*40,
            VOICE_SERVICE_TOKEN='synthetic-voice-' + 'x'*40, VEDOCR_SERVICE_URL='http://127.0.0.1:8766',
            VOICE_SERVICE_URL='http://127.0.0.1:8767', ALLOWED_HOSTS=['localhost'])

    def test_unknown_wrapper_arguments_are_rejected_instead_of_ignored(self):
        with self.assertRaises(SystemExit) as raised:
            runtime.main(['status', '--misspelled-setting'])
        self.assertEqual(2, raised.exception.code)

    def test_configured_service_ports_are_used(self):
        self.assertEqual(8766, runtime.private_port('http://127.0.0.1:8766'))
        self.assertEqual(8001, runtime.private_port('http://127.0.0.1:8001/'))

    def test_invalid_or_public_private_service_origins_are_rejected(self):
        for url in ('http://example.com:8766', 'http://127.0.0.1:0', 'http://127.0.0.1:99999',
                    'http://user:secret@127.0.0.1:8766', 'http://127.0.0.1:8766/redirect',
                    'http://127.0.0.1:8766?token=secret', 'https://127.0.0.1:8766'):
            with self.subTest(url=url), self.assertRaises(runtime.RuntimeFailure): runtime.private_port(url)

    def test_recycled_pid_does_not_authorize_stop(self):
        self.assertFalse(runtime.same_process({'pid': 42, 'born': 'old'}, [{'pid': 42, 'born': 'new'}]))
        self.assertFalse(runtime.same_process({'pid': 42}, [{'pid': 42, 'born': 'new'}]))
        self.assertTrue(runtime.same_process({'pid': 42, 'born': 'new'}, [{'pid': 42, 'born': 'new'}]))

    def test_unrelated_port_owner_is_rejected(self):
        snapshot = {'listeners': [{'port': 8000, 'address': '127.0.0.1', 'pid': 10}],
            'processes': [{'pid': 10, 'parent': 1, 'born': 'now', 'command': 'other-server.py'}]}
        with self.assertRaises(runtime.RuntimeFailure): runtime.observed('django', 8000, snapshot, self.args())

    def test_windows_redirector_ancestry_identifies_existing_backend(self):
        snapshot = {'listeners': [{'port': 8000, 'address': '127.0.0.1', 'pid': 11}], 'processes': [
            {'pid': 10, 'parent': 1, 'born': 'now', 'command': 'D:/VedAmrit/backend/.venv/Scripts/python.exe -B manage.py runserver'},
            {'pid': 11, 'parent': 10, 'born': 'later', 'command': 'C:/Python/python.exe -B manage.py runserver'}]}
        self.assertEqual(11, runtime.observed('django', 8000, snapshot, self.args())['pid'])
        args = self.args(); args.connection_mode = 'wifi'; args.lan_address = '192.168.1.3'
        with self.assertRaises(runtime.RuntimeFailure): runtime.observed('django', 8000, snapshot, args)

    def test_worker_redirector_is_not_counted_as_duplicate_worker(self):
        command = 'D:/VedAmrit/backend/.venv/Scripts/python.exe manage.py process_medical_documents'
        rows = [{'pid': 10, 'parent': 1, 'born': 'now', 'command': command},
                {'pid': 11, 'parent': 10, 'born': 'later', 'command': command}]
        self.assertEqual(11, runtime.observed('worker', None, {'processes': rows}, self.args())['pid'])
        rows.append({'pid': 12, 'parent': 1, 'born': 'now', 'command': command})
        with self.assertRaises(runtime.RuntimeFailure): runtime.observed('worker', None, {'processes': rows}, self.args())

    def test_isolated_one_shot_worker_is_not_a_second_runtime_worker(self):
        command = 'D:/VedAmrit/backend/.venv/Scripts/python.exe manage.py process_medical_documents'
        rows = [{'pid': 10, 'parent': 1, 'born': 'now', 'command': command},
                {'pid': 11, 'parent': 1, 'born': 'now', 'command': command + ' --once'}]
        self.assertEqual(10, runtime.observed('worker', None, {'processes': rows}, self.args())['pid'])

    def test_private_service_is_not_accepted_on_all_interfaces(self):
        snapshot = {'listeners': [{'port': 8766, 'address': '0.0.0.0', 'pid': 10}],
            'processes': [{'pid': 10, 'parent': 1, 'born': 'now', 'command': 'C:/OCR/.venv/Scripts/python.exe -m uvicorn main:app'}]}
        with self.assertRaises(runtime.RuntimeFailure): runtime.observed('ocr', 8766, snapshot, self.args())

    def test_credentials_never_follow_readiness_redirects(self):
        with ReadinessServer() as destination, ReadinessServer(status=302, location=destination.url) as source:
            self.assertEqual((False, {}), runtime.request_json(source.url, 'synthetic-private-token'))
            self.assertEqual([], destination.requests)

    def test_voice_readiness_requires_both_playback_models(self):
        with patch.object(runtime, 'request_json', return_value=(True, {'api_version': '1', 'ready': True,
                'profiles': [{'profile': 'mms_hi', 'state': 'disabled'}, {'profile': 'system_speech_en', 'state': 'ready'}]})):
            self.assertFalse(runtime.service_ready('voice', self.settings()))

    def test_ocr_launch_receives_the_backend_token_and_configured_port(self):
        with patch('dotenv.dotenv_values', return_value={}), patch.object(Path, 'is_file', return_value=True), \
             patch.object(runtime.shutil, 'which', return_value='tesseract'), \
             patch.dict(runtime.os.environ, {'DJANGO_SECRET_KEY': 'synthetic-jwt', 'POSTGRES_PASSWORD': 'synthetic-db'}):
            command, cwd, env = runtime.service_command('ocr', self.args(), self.settings(), 8766)
        self.assertEqual(self.settings().VEDOCR_SERVICE_TOKEN, env['VEDOCR_SERVICE_TOKEN'])
        self.assertIn('8766', command)
        self.assertNotIn('DJANGO_SECRET_KEY', env); self.assertNotIn('POSTGRES_PASSWORD', env)
        self.assertNotIn(env['VEDOCR_SERVICE_TOKEN'], ' '.join(command))

    def test_voice_launch_preserves_english_and_hindi_with_offline_cached_models(self):
        cfg = {'VOICE_PROFILES': 'mms_hi,system_speech_en', 'VOICE_WORKER_PYTHON': 'D:/voice/python.exe'}
        with patch('dotenv.dotenv_values', return_value=cfg), patch.object(Path, 'is_file', return_value=True):
            command, cwd, env = runtime.service_command('voice', self.args(), self.settings(), 8767)
        self.assertIn('8767', command); self.assertIn('--factory', command)
        self.assertEqual('1', env['HF_HUB_OFFLINE']); self.assertEqual(cfg['VOICE_PROFILES'], env['VOICE_PROFILES'])
        self.assertEqual(self.settings().VOICE_SERVICE_TOKEN, env['VOICE_SERVICE_TOKEN'])
        self.assertNotIn(env['VOICE_SERVICE_TOKEN'], ' '.join(command))

    def test_missing_profiles_fail_before_launch(self):
        with patch('dotenv.dotenv_values', return_value={'VOICE_PROFILES': ''}), patch.object(Path, 'is_file', return_value=True):
            with self.assertRaises(runtime.RuntimeFailure): runtime.service_command('voice', self.args(), self.settings(), 8767)

    def test_usb_conflicting_reverse_is_never_overwritten(self):
        responses = [SimpleNamespace(returncode=0, stdout='device'),
                     SimpleNamespace(returncode=0, stdout='UsbFfs tcp:8000 tcp:9999')]
        with patch.object(Path, 'is_file', return_value=True), patch.object(runtime.subprocess, 'run', side_effect=responses) as run:
            self.assertEqual('conflict', runtime.adb_status(self.args(), repair=True))
            self.assertEqual(2, run.call_count)

    def test_disconnected_phone_is_reported_without_failing_services(self):
        with patch.object(Path, 'is_file', return_value=True), patch.object(runtime.subprocess, 'run', return_value=SimpleNamespace(returncode=1, stdout='')):
            self.assertEqual('device_unavailable', runtime.adb_status(self.args(), repair=True))

    def test_exited_children_restart_with_bounded_failure_and_nonzero_exit(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp); args = self.args()
            snapshot = {'processes': [{'pid': runtime.os.getpid(), 'born': 'now'}], 'listeners': []}
            child = Mock(pid=123, returncode=1); child.poll.return_value = 1
            with patch.object(runtime, 'inventory', return_value=snapshot), \
                 patch.object(runtime, 'load_configuration', return_value=(self.settings(), {'worker': None}, {'fingerprint': 'synthetic'})), \
                 patch.object(runtime, 'service_command', return_value=(['synthetic'], folder, {})), \
                 patch.object(runtime, 'observed', return_value=None), \
                 patch.object(runtime.subprocess, 'Popen', return_value=child) as launch, \
                 patch.object(runtime.time, 'sleep'), patch.object(runtime, 'adb_status', return_value='device_unavailable'):
                self.assertEqual(1, runtime.supervise(args, folder))
            self.assertEqual(3, launch.call_count)
            state = runtime.read_state(folder)
            self.assertEqual('failed', state['phase']); self.assertIn('exited repeatedly', state['error'])
            self.assertTrue(state['owned_children_stopped'])

    @unittest.skipUnless(runtime.os.name == 'nt', 'Windows supervisor integration')
    def test_real_exited_child_restarts_and_owned_tree_stops(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp); backend = root / 'backend'; backend.mkdir()
            folder = root / 'runtime'; folder.mkdir()
            script = backend / 'process_medical_documents.py'
            count = backend / 'starts.txt'
            script.write_text("from pathlib import Path\nimport time\np=Path(__file__).with_name('starts.txt')\nn=int(p.read_text())+1 if p.exists() else 1\np.write_text(str(n))\nif n==1: raise SystemExit(7)\nwhile True: time.sleep(.1)\n")
            args = self.args(); args.root = root; args.connection_mode = 'emulator'
            def stop_after_restart():
                deadline = time.monotonic() + 35
                while time.monotonic() < deadline:
                    if count.exists() and count.read_text() == '2': break
                    time.sleep(.1)
                (folder / 'stop.flag').touch()
            stopper = threading.Thread(target=stop_after_restart, daemon=True); stopper.start()
            with patch.object(runtime, 'load_configuration', return_value=(self.settings(), {'worker': None}, {'fingerprint': 'synthetic'})), \
                 patch.object(runtime, 'service_command', return_value=([runtime.sys.executable, '-B', str(script)], backend, dict(runtime.os.environ))):
                code = runtime.supervise(args, folder)
            stopper.join(timeout=2)
            self.assertEqual(0, code)
            self.assertEqual('2', count.read_text())
            state = runtime.read_state(folder)
            self.assertEqual('stopped', state['phase'])
            self.assertTrue(state['owned_children_stopped'])

    def test_final_status_write_failure_still_releases_supervisor_lock(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp); (folder / 'stop.flag').touch()
            lock = Mock()
            with patch('filelock.FileLock', return_value=lock), \
                 patch.object(runtime, 'inventory', return_value={'processes': []}), \
                 patch.object(runtime, 'write_state', side_effect=[None, OSError('synthetic write failure')]), \
                 patch.object(runtime, 'load_configuration', return_value=(self.settings(), {}, {'fingerprint': 'synthetic'})):
                with self.assertRaises(OSError): runtime.supervise(self.args(), folder)
            lock.release.assert_called_once()

    def test_transient_outage_after_long_uptime_gets_a_new_recovery_deadline(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp); clock = [1000]
            def route(*args, **kwargs):
                if clock[0] == 1000: clock[0] = 2000
                else: (folder / 'stop.flag').touch()
                return 'not_required'
            with patch.object(runtime, 'inventory', return_value={'processes': [], 'listeners': []}), \
                 patch.object(runtime, 'load_configuration', return_value=(self.settings(), {'django': 8000}, {'fingerprint': 'synthetic'})), \
                 patch.object(runtime, 'service_command', return_value=([], folder, {})), \
                 patch.object(runtime, 'observed', return_value={'pid': 77, 'born': 'synthetic'}), \
                 patch.object(runtime, 'service_ready', side_effect=[True, False]), \
                 patch.object(runtime.time, 'monotonic', side_effect=lambda: clock[0]), \
                 patch.object(runtime.time, 'sleep'), patch.object(runtime, 'adb_status', side_effect=route):
                self.assertEqual(0, runtime.supervise(self.args(), folder))
            self.assertNotIn('error', runtime.read_state(folder))


if __name__ == '__main__': unittest.main()
