from rest_framework import serializers
from .models import ServiceProvider, ServiceRequest
from apps.accounts.serializers import UserSerializer


class ServiceProviderSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = ServiceProvider
        fields = '__all__'


class ServiceProviderCreateSerializer(serializers.ModelSerializer):
    # Portfolio rasmlari uchun maksimal ruxsat etilgan son.
    MAX_PORTFOLIO_IMAGES = 20

    class Meta:
        model = ServiceProvider
        # Faqat foydalanuvchi kiritadigan maydonlar (mass-assignment oldini oladi).
        # Server boshqaradigan maydonlar — `user`, `is_available`,
        # `completed_projects`, `expires_at`, `created_at` — bu yerda yo'q.
        fields = [
            'id', 'kind', 'specialization', 'experience_years', 'bio',
            'hourly_rate', 'portfolio_images', 'skills',
        ]

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)

    def validate_portfolio_images(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Portfolio rasmlari ro'yxat bo'lishi kerak.")
        if len(value) > self.MAX_PORTFOLIO_IMAGES:
            raise serializers.ValidationError(
                f"Portfolio rasmlari {self.MAX_PORTFOLIO_IMAGES} tadan oshmasligi kerak."
            )
        for item in value:
            if not isinstance(item, str):
                raise serializers.ValidationError("Har bir portfolio rasmi URL (matn) bo'lishi kerak.")
        return value


class ServiceRequestSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source='client.get_full_name', read_only=True)
    provider_name = serializers.CharField(source='provider.user.get_full_name', read_only=True)

    class Meta:
        model = ServiceRequest
        fields = '__all__'
        read_only_fields = ['client']
