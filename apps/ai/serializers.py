from rest_framework import serializers


class AIMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=['user', 'assistant', 'system'])
    content = serializers.CharField(max_length=4000, trim_whitespace=True)


class AIChatRequestSerializer(serializers.Serializer):
    messages = AIMessageSerializer(many=True, allow_empty=False)
    # Javob tili (ixtiyoriy) — mos system prompt va bilim bazasi bo'laklari tanlanadi.
    lang = serializers.CharField(max_length=5, required=False, allow_blank=True)

    def validate_messages(self, value):
        if value[-1]['role'] != 'user':
            raise serializers.ValidationError(
                "Oxirgi xabar 'user' roli bilan bo'lishi kerak."
            )
        return value
