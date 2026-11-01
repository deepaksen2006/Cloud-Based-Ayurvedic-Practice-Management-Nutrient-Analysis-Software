"""Fixed-operation localhost client; never forwards patient auth or owner metadata."""
import hashlib
import http.client
import json
import math
import socket
import threading
import time
from urllib.parse import urlsplit

from django.conf import settings

from .audio import MAX_OUTPUT, output_metadata
from .errors import GatewayError

MODELS = {"indicconformer_hi": "ai4bharat/indic-conformer-600m-multilingual", "whisper_en": "base.en",
          "whisper_hi": "medium", "mms_hi": "facebook/mms-tts-hin", "system_speech_en": "Windows.System.Speech", "ollama": "gemma3:4b"}


def strict_json(raw):
    def pairs(items):
        value = {}
        for k, v in items:
            if k in value:
                raise ValueError()
            value[k] = v
        return value
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))


def ensure(condition):
    if not condition:
        raise GatewayError("upstream_invalid", 502)


def configuration():
    try:
        # The existing backend retains a development fallback for unrelated work;
        # the opt-in voice boundary must not accept its publicly known JWT key.
        if settings.SECRET_KEY == "dev-only-change-this":
            raise ValueError()
        url = urlsplit(settings.VOICE_SERVICE_URL)
        if url.scheme != "http" or url.hostname not in ("127.0.0.1", "::1") or url.path not in ("", "/") or url.username or url.password or url.query or url.fragment:
            raise ValueError()
        port = url.port or 80
        if url.port == 0 or not 1 <= port <= 65535:
            raise ValueError()
        token, signing_key = settings.VOICE_SERVICE_TOKEN, settings.VOICE_CONTEXT_SIGNING_KEY
        if any(not isinstance(s, str) or len(s) < 32 or not s.isascii() or any(c.isspace() for c in s) for s in (token, signing_key)):
            raise ValueError()
        if not 1 <= settings.VOICE_SERVICE_TIMEOUT <= 60 or not 1 <= settings.VOICE_CONTEXT_MAX_AGE <= 1800:
            raise ValueError()
        return url.hostname, port, token
    except (ValueError, TypeError):
        raise GatewayError("voice_unavailable", 503, True) from None


class VoiceClient:
    def _request(self, path, request_id, *, data=None, mime=None, binary=False):
        host, port, token = configuration()
        connection = http.client.HTTPConnection(host, port, timeout=min(2, settings.VOICE_SERVICE_TIMEOUT))
        expired = threading.Event()
        active_socket = None
        def interrupt():
            expired.set()
            if active_socket:
                try:
                    active_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            connection.close()
        watchdog = threading.Timer(settings.VOICE_SERVICE_TIMEOUT, interrupt)
        watchdog.daemon = True
        deadline = time.monotonic() + settings.VOICE_SERVICE_TIMEOUT
        try:
            watchdog.start()
            connection.connect()
            active_socket = connection.sock
            connection.sock.settimeout(max(.01, deadline - time.monotonic()))
            headers = {"Authorization": "Bearer " + token, "X-Request-ID": request_id, "Accept": "audio/wav" if binary else "application/json"}
            if mime:
                headers["Content-Type"] = mime
            connection.request("POST" if data is not None else "GET", path, body=data, headers=headers)
            response = connection.getresponse()
            limit = MAX_OUTPUT if binary and response.status == 200 else 32768
            raw = bytearray()
            while True:
                if expired.is_set() or time.monotonic() >= deadline:
                    raise TimeoutError()
                chunk = response.read1(min(65536, limit + 1 - len(raw)))
                if expired.is_set() or time.monotonic() >= deadline:
                    raise TimeoutError()
                raw.extend(chunk)
                ensure(len(raw) <= limit)
                if not chunk:
                    break
            if response.status in (408, 504):
                raise GatewayError("voice_timeout", 504, True)
            if response.status == 429:
                raise GatewayError("queue_full", 429, True)
            if response.status in (401, 403, 500, 502, 503):
                raise GatewayError("voice_unavailable", 503, True)
            ensure(response.status == 200)
            headers = {k.lower(): v for k, v in response.getheaders()}
            ensure(headers.get("x-request-id") == request_id)
            if binary:
                ensure(headers.get("content-type", "").split(";", 1)[0] == "audio/wav")
                return bytes(raw), headers
            ensure(headers.get("content-type", "").split(";", 1)[0] == "application/json")
            value = strict_json(raw)
            ensure(isinstance(value, dict))
            return value
        except (TimeoutError, socket.timeout):
            raise GatewayError("voice_timeout", 504, True) from None
        except (OSError, http.client.HTTPException):
            raise GatewayError("voice_timeout" if expired.is_set() else "voice_unavailable", 504 if expired.is_set() else 503, True) from None
        except (ValueError, RecursionError, UnicodeError):
            raise GatewayError("upstream_invalid", 502) from None
        finally:
            watchdog.cancel()
            connection.close()

    def transcribe(self, audio, language, duration, request_id):
        value = self._request("/api/v1/transcribe?locale=" + language, request_id, data=audio, mime="audio/wav")
        ensure(isinstance(value, dict))
        profile = "indicconformer_hi" if language == "hi" else "whisper_en"
        ensure(value.get("request_id") == request_id and value.get("locale") == language and value.get("profile") == profile)
        transcript = value.get("transcript")
        ensure(isinstance(transcript, str) and len(transcript) <= 500 and value.get("status") in ("transcribed", "no_speech"))
        ensure((value["status"] == "transcribed") == bool(transcript.strip()))
        observed = value.get("duration_seconds")
        ensure(type(observed) in (int, float) and math.isfinite(observed) and abs(observed - duration) < .0001)
        return {"transcript": transcript if transcript.strip() else "", "status": value["status"], "profile": profile, "duration_seconds": duration}

    def synthesize(self, text, language, request_id):
        body = json.dumps({"locale": language, "text": text}, ensure_ascii=False).encode("utf8")
        raw, headers = self._request("/api/v1/synthesize", request_id, data=body, mime="application/json", binary=True)
        rate, duration = output_metadata(raw)
        profile = "mms_hi" if language == "hi" else "system_speech_en"
        ensure(headers.get("x-voice-profile") == profile and headers.get("x-audio-sample-rate") == str(rate)
               and headers.get("x-audio-sha256") == hashlib.sha256(raw).hexdigest())
        return raw, rate, duration

    def interpret(self, transcript, context, question, request_id):
        body = {"locale": context["locale"], "transcript": transcript, "question": question,
                "bank_version": context["bank_version"], "revision": context["revision"], "purpose": "answer"}
        encoded = json.dumps(body, ensure_ascii=False).encode("utf8")
        ensure(len(encoded) <= 16384)
        value = self._request("/api/v1/interpret-answer", request_id, data=encoded, mime="application/json")
        ensure(isinstance(value, dict) and {"status", "candidate_option_ids", "option_id", "requires_confirmation", "command", "reason", "source"} <= value.keys())
        ensure(type(value.get("revision")) is int)
        for field, expected in (("request_id", request_id), ("locale", context["locale"]), ("bank_version", context["bank_version"]),
                                ("revision", context["revision"]), ("component", question["component"]), ("question_id", question["id"]), ("source", "deterministic")):
            ensure(value.get(field) == expected)
        status, ids = value.get("status"), value.get("candidate_option_ids")
        allowed = {o["id"] for o in question["options"]}
        ensure(isinstance(ids, list) and all(isinstance(i, str) and i in allowed for i in ids) and len(set(ids)) == len(ids))
        ensure(status in ("matched", "ambiguous", "no_match", "error", "command"))
        ensure(value.get("option_id") == (ids[0] if status == "matched" and len(ids) == 1 else None))
        ensure(value.get("requires_confirmation") is (status == "matched"))
        ensure((status == "matched" and len(ids) == 1) or (status == "ambiguous" and len(ids) >= 2) or (status in ("no_match", "error", "command") and not ids))
        ensure(value.get("command") in ("repeat", "stop", "pause", "back") if status == "command" else value.get("command") is None)
        reasons = {"exact_label_or_reviewed_alias", "explicit_option_command", "invalid_transcript", "empty_transcript", "negation_or_correction", "not_an_explicit_choice", "option_out_of_range", ""}
        ensure(isinstance(value.get("reason"), str) and value["reason"] in reasons)
        return {k: value[k] for k in ("status", "candidate_option_ids", "option_id", "requires_confirmation", "command", "reason", "source")}

    def capabilities(self, request_id):
        value = self._request("/api/v1/capabilities", request_id)
        ensure(isinstance(value, dict))
        ensure(value.get("api_version") == "1" and value.get("languages") == ["hi", "en"] and value.get("stores_audio") is False)
        ensure(value.get("interpretation") == {"deterministic": True, "llm_answer_selection": False})
        profiles = value.get("profiles")
        ensure(isinstance(profiles, list) and len(profiles) == len(MODELS))
        states = {}
        for p in profiles:
            ensure(isinstance(p, dict) and isinstance(p.get("profile"), str) and p["profile"] in MODELS and p["profile"] not in states)
            ensure(p.get("model") == MODELS[p["profile"]] and p.get("state") in ("disabled", "loading", "ready", "unavailable", "stopped"))
            states[p["profile"]] = p["state"]
        ensure(value.get("audio") == {"mime_types": ["audio/wav", "audio/x-wav"], "sample_rate": 16000, "channels": 1,
                                      "sample_width": 2, "min_seconds": 1, "max_seconds": 15, "max_bytes": 524288})
        return {"asr": {"hi": {"profile": "indicconformer_hi", "state": states["indicconformer_hi"]},
                        "en": {"profile": "whisper_en", "state": states["whisper_en"]}},
                "tts": {"hi": {"profile": "mms_hi", "state": states["mms_hi"]}, "en": {"profile": "system_speech_en", "state": states["system_speech_en"]}},
                "question_help": False}
