"""Model-free local launcher checks; no real socket, subprocess or secrets."""
import importlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch
import run_local_voice_service as launcher


class LauncherTests(unittest.TestCase):
    def config(self):
        return {"DJANGO_DEBUG":"True","VOICE_GATEWAY_ENABLED":"true",
                "VOICE_SERVICE_URL":"http://127.0.0.1:8765","VOICE_SERVICE_TOKEN":"synthetic-private-token-"+"x"*40,
                "VOICE_PROFILES":"whisper_en,system_speech_en"}

    def opener(self, ready=True):
        response=MagicMock()
        response.__enter__.return_value.read.return_value=json.dumps({"api_version":"1","ready":ready,
            "profiles":[{"profile":p,"state":"ready" if ready else "unavailable"} for p in ("whisper_en","system_speech_en")]}).encode()
        return Mock(open=Mock(return_value=response))

    def test_import_does_not_load_config_connect_or_start_workers(self):
        with patch("dotenv.dotenv_values") as config, patch.object(launcher.socket,"create_connection") as sock, patch.object(launcher.subprocess,"run") as child:
            importlib.reload(launcher)
            config.assert_not_called();sock.assert_not_called();child.assert_not_called()

    def test_ready_authenticated_service_is_reused(self):
        opener=self.opener()
        with patch("dotenv.dotenv_values",return_value=self.config()), patch.object(launcher.socket,"create_connection",return_value=MagicMock()), \
             patch.object(launcher.urllib.request,"build_opener",return_value=opener), patch.object(launcher.subprocess,"run") as child:
            launcher.main();child.assert_not_called()
            self.assertIn("Authorization",opener.open.call_args.args[0].headers)

    def test_unavailable_occupied_service_does_not_start_duplicate(self):
        with patch("dotenv.dotenv_values",return_value=self.config()), patch.object(launcher.socket,"create_connection",return_value=MagicMock()), \
             patch.object(launcher.urllib.request,"build_opener",return_value=self.opener(False)), patch.object(launcher.subprocess,"run") as child:
            with self.assertRaises(RuntimeError):launcher.main()
            child.assert_not_called()

    def test_start_child_offline_without_backend_credentials(self):
        with patch("dotenv.dotenv_values",return_value=self.config()), patch.object(launcher.socket,"create_connection",side_effect=OSError()), \
             patch.object(launcher.Path,"is_file",return_value=True), patch.object(launcher.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as child, \
             patch.dict(launcher.os.environ,{"DJANGO_SECRET_KEY":"synthetic-jwt-key","POSTGRES_PASSWORD":"synthetic-db-key","VOICE_CONTEXT_SIGNING_KEY":"synthetic-context"}):
            launcher.main();env=child.call_args.kwargs["env"]
            self.assertEqual(env["HF_HUB_OFFLINE"],"1");self.assertEqual(env["TRANSFORMERS_OFFLINE"],"1")
            self.assertNotIn("DJANGO_SECRET_KEY",env);self.assertNotIn("POSTGRES_PASSWORD",env);self.assertNotIn("VOICE_CONTEXT_SIGNING_KEY",env)

    def test_production_settings_are_rejected_before_connecting(self):
        config=self.config();config["DJANGO_DEBUG"]="False"
        with patch("dotenv.dotenv_values",return_value=config), patch.object(launcher.socket,"create_connection") as sock:
            with self.assertRaises(RuntimeError):launcher.main()
            sock.assert_not_called()


if __name__=="__main__":unittest.main()
