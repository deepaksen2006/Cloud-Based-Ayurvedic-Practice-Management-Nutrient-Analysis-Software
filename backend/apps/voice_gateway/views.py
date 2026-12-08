import hashlib
from uuid import UUID, uuid4

from django.conf import settings
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework import permissions
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from apps.authentication.authentication import SessionJWTAuthentication as JWTAuthentication

from . import contexts
from .audio import MAX_INPUT, input_duration
from .client import VoiceClient, configuration, strict_json
from .contracts import load_manifest
from .errors import GatewayError
from .serializers import ContextSerializer, InterpretationSerializer, SynthesisSerializer
from . import translations


class VoiceThrottle(UserRateThrottle):
    scope = "voice_gateway"

    def get_rate(self):
        return settings.VOICE_GATEWAY_RATE


class AudioThrottle(VoiceThrottle):
    scope = "voice_gateway_audio"

    def get_rate(self):
        return settings.VOICE_GATEWAY_AUDIO_RATE


@method_decorator(sensitive_post_parameters("__ALL__"), name="dispatch")
class GatewayView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = []  # Never invoke multipart/file upload spooling.
    renderer_classes = [JSONRenderer]
    throttle_classes = [VoiceThrottle]

    def initial(self, request, *args, **kwargs):
        self.request_id = str(uuid4())
        super().initial(request, *args, **kwargs)
        if request.headers.get("X-Request-ID"):
            try:
                self.request_id = str(UUID(request.headers["X-Request-ID"]))
            except ValueError:
                raise GatewayError("invalid_request") from None
        if request.query_params:
            raise GatewayError("invalid_request")
        if not settings.VOICE_GATEWAY_ENABLED:
            raise GatewayError("voice_disabled", 503, True)
        configuration()

    def handle_exception(self, exc):
        if isinstance(exc, GatewayError):
            code, status, retryable = exc.code, exc.status, exc.retryable
        elif isinstance(exc, APIException):
            status = exc.status_code
            code = {400: "invalid_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed", 406: "invalid_request", 415: "unsupported_format", 429: "rate_limited"}.get(status, "invalid_request")
            retryable = status == 429
        else:
            code, status, retryable = "internal_error", 500, False
        headers = {"WWW-Authenticate": 'Bearer realm="api"'} if status == 401 else {}
        if status == 429:
            headers["Retry-After"] = "60" if code == "rate_limited" else "1"
        return Response({"error": {"code": code, "message": "Voice request could not be completed.", "retryable": retryable},
                         "request_id": getattr(self, "request_id", None)}, status=status, headers=headers)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["X-Request-ID"] = getattr(self, "request_id", "")
        return response

    def read(self, request, limit):
        if request.headers.get("Content-Encoding", "identity") != "identity":
            raise GatewayError("unsupported_format", 415)
        length = request.META.get("CONTENT_LENGTH", "")
        if length:
            try:
                length = int(length)
            except ValueError:
                raise GatewayError("invalid_request") from None
            if length < 0:
                raise GatewayError("invalid_request")
            if length > limit:
                raise GatewayError("payload_too_large", 413)
        # Raw HttpRequest.read avoids Request.body caching and all upload handlers.
        raw = request._request.read(limit + 1)
        if len(raw) > limit:
            raise GatewayError("payload_too_large", 413)
        return raw

    def payload(self, request, serializer_class):
        # Django parses media-type parameters; DRF's property retains the raw
        # header. Retrofit/Gson legitimately sends application/json; charset=UTF-8.
        if request._request.content_type != "application/json":
            raise GatewayError("unsupported_format", 415)
        try:
            value = strict_json(self.read(request, 16384))
        except (ValueError, RecursionError, UnicodeError):
            raise GatewayError("invalid_request") from None
        serializer = serializer_class(data=value)
        if not serializer.is_valid():
            # Deliberately avoid echoing invalid transcripts or client field values.
            if isinstance(value, dict) and "locale" in value and value["locale"] not in ("hi", "hi-IN", "en", "en-IN", "en-US"):
                raise GatewayError("unsupported_language", 422)
            raise ValidationError("Invalid voice request.")
        return serializer.validated_data


class ManifestView(GatewayView):
    def get(self, request):
        manifest = load_manifest()
        return Response({k: manifest[k] for k in ("schema_version", "bank_version", "presentation_locale", "components")})


class ContextView(GatewayView):
    def post(self, request):
        return Response(contexts.issue(request.user, self.payload(request, ContextSerializer)), status=201)


class HindiTranslationsView(GatewayView):
    def get(self, request):
        return Response(translations.load_catalog())


class CapabilitiesView(GatewayView):
    def get(self, request):
        manifest = load_manifest()
        hi = translations.metadata()
        return Response({"request_id": self.request_id, "protocol": "synchronous-v1", "bank_version": manifest["bank_version"],
                         "question_locales": ["en", "hi"] if hi["enabled"] else ["en"], "translations": {"hi": hi}, "input_locales": ["hi", "en"], "stores_audio": False,
                         **VoiceClient().capabilities(self.request_id)})


class TranscribeView(GatewayView):
    throttle_classes = [AudioThrottle]

    def post(self, request):
        token = request.headers.get("X-Voice-Context")
        context, question = contexts.validate(request.user, token)
        if request.content_type not in ("audio/wav", "audio/x-wav"):
            raise GatewayError("unsupported_format", 415)
        raw = self.read(request, MAX_INPUT)
        duration = input_duration(raw, request.content_type)
        result = VoiceClient().transcribe(raw, context["locale"], duration, self.request_id)
        contexts.validate(request.user, token)  # Recheck owner/version/expiry after I/O.
        return Response({"request_id": self.request_id, **contexts.public_binding(context),
                         "question": {"component": question["component"], "id": question["id"]}, **result})


INSTRUCTIONS = {
    "en": {"answer_prompt": "Please speak your answer.", "retry": "Please try again or type your answer.", "confirmation": "Is that correct? Please say yes or no."},
    "hi": {"answer_prompt": "कृपया अपना उत्तर बोलिए।", "retry": "कृपया दोबारा कोशिश करें या अपना उत्तर लिखें।", "confirmation": "क्या यह सही है? कृपया हाँ या नहीं कहिए।"},
}


class SynthesizeView(GatewayView):
    def post(self, request):
        data = self.payload(request, SynthesisSerializer)
        context, question = contexts.validate(request.user, data["context"])
        if data["purpose"] == "instruction":
            text = INSTRUCTIONS[context["locale"]][data["instruction"]]
        else:
            if context["locale"] == "hi" and context.get("question_locale", "en") != "hi":
                raise GatewayError("translation_unavailable", 422)
            spoken = translations.localized_question(context, question)
            if data["purpose"] == "question":
                words = ("एक", "दो", "तीन", "चार")
                text = spoken["prompt"] + "\n" + "\n".join(
                    (f"विकल्प {words[i-1]}। " if context["locale"] == "hi" else f"Option {i}. ") + o["label"]
                    for i, o in enumerate(spoken["options"], 1))
            else:
                option = next((o for o in spoken["options"] if o["id"] == data["option_id"]), None)
                if option is None:
                    raise GatewayError("invalid_option")
                text = ("आपने चुना: " + option["label"] + " क्या यह सही है?" if context["locale"] == "hi"
                        else "You selected: " + option["label"] + ". Is that correct?")
        if len(text) > 2000:
            raise GatewayError("prompt_too_large", 422)
        raw, rate, duration = VoiceClient().synthesize(text, context["locale"], self.request_id)
        contexts.validate(request.user, data["context"])
        response = HttpResponse(raw, content_type="audio/wav")
        response["X-Audio-Sample-Rate"] = str(rate)
        response["X-Audio-Duration-Seconds"] = str(duration)
        response["X-Audio-SHA256"] = hashlib.sha256(raw).hexdigest()
        response["X-Voice-Context-ID"] = context["context_id"]
        response["X-Voice-Bank-Version"] = context["bank_version"]
        response["X-Voice-Question-Locale"] = context.get("question_locale", "en")
        if context.get("translation_version"):
            response["X-Voice-Translation-Version"] = context["translation_version"]
        return response


class InterpretView(GatewayView):
    def post(self, request):
        data = self.payload(request, InterpretationSerializer)
        context, question = contexts.validate(request.user, data["context"])
        spoken = translations.localized_question(context, question)
        if spoken is not question:
            # Both exact translated labels and canonical English labels retain
            # the same IDs. No free client text, scoring or LLM selection.
            spoken = {**spoken, "options": [{**o, "aliases": [original["label"]]}
                for o, original in zip(spoken["options"], question["options"])]}
        result = VoiceClient().interpret(data["transcript"], context, spoken, self.request_id)
        contexts.validate(request.user, data["context"])
        return Response({"request_id": self.request_id, **contexts.public_binding(context),
                         "question": {"component": question["component"], "id": question["id"]}, **result})
