from rest_framework import serializers


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - set(self.fields):
            raise serializers.ValidationError("Invalid request fields.")
        return super().to_internal_value(data)


class ContextSerializer(StrictSerializer):
    client_assessment_id = serializers.UUIDField()
    bank_version = serializers.RegexField(r"^[a-f0-9]{64}$")
    component = serializers.ChoiceField(choices=("prakriti", "vikriti", "agni"))
    question_id = serializers.CharField(max_length=80)
    locale = serializers.ChoiceField(choices=("hi", "hi-IN", "en", "en-IN", "en-US"))
    question_locale = serializers.ChoiceField(choices=("en", "hi"), default="en")
    translation_version = serializers.RegexField(r"^[a-f0-9]{64}$", required=False)
    assessment_id = serializers.IntegerField(min_value=1, required=False)
    assessment_version = serializers.RegexField(r"^[a-f0-9]{64}$", required=False)

    def validate(self, attrs):
        if ("assessment_id" in attrs) != ("assessment_version" in attrs):
            raise serializers.ValidationError("Assessment ID and version must be paired.")
        if attrs["question_locale"] == "hi":
            if not attrs["locale"].startswith("hi") or "translation_version" not in attrs:
                raise serializers.ValidationError("Hindi presentation requires its version and Hindi locale.")
        elif "translation_version" in attrs:
            raise serializers.ValidationError("Translation version requires Hindi presentation.")
        return attrs


class InterpretationSerializer(StrictSerializer):
    context = serializers.CharField(max_length=4096, trim_whitespace=False)
    transcript = serializers.CharField(max_length=500, allow_blank=True, trim_whitespace=False)


class SynthesisSerializer(StrictSerializer):
    context = serializers.CharField(max_length=4096, trim_whitespace=False)
    purpose = serializers.ChoiceField(choices=("question", "option", "instruction"))
    option_id = serializers.CharField(max_length=80, required=False)
    instruction = serializers.ChoiceField(choices=("answer_prompt", "retry", "confirmation"), required=False)

    def validate(self, attrs):
        if ("option_id" in attrs) != (attrs["purpose"] == "option") or ("instruction" in attrs) != (attrs["purpose"] == "instruction"):
            raise serializers.ValidationError("Purpose fields do not match.")
        return attrs
