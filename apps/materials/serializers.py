import os

from rest_framework import serializers
from .models import MaterialStore, Material, MaterialRating

# Rasm yuklash uchun hajm va tur cheklovi (DoS/storage abuse oldini oladi).
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5MB
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
ALLOWED_IMAGE_CONTENT_TYPES = {'image/jpeg', 'image/png', 'image/webp'}


def validate_material_image(image):
    """Material/do'kon rasmi hajmi va turini tekshiradi."""
    if image is None:
        return image
    if image.size > MAX_IMAGE_SIZE:
        raise serializers.ValidationError(
            f"Rasm hajmi {MAX_IMAGE_SIZE // (1024 * 1024)}MB dan oshmasligi kerak."
        )
    name = (getattr(image, 'name', '') or '').lower()
    ext = os.path.splitext(name)[1]
    content_type = (getattr(image, 'content_type', '') or '').lower()
    if ext:
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise serializers.ValidationError("Faqat JPG, JPEG, PNG yoki WEBP rasm yuklash mumkin.")
    elif content_type and content_type not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise serializers.ValidationError("Faqat JPG, JPEG, PNG yoki WEBP rasm yuklash mumkin.")
    return image


class MaterialRatingSerializer(serializers.ModelSerializer):
    user_detail = serializers.SerializerMethodField()

    class Meta:
        model = MaterialRating
        fields = ['id', 'stars', 'comment', 'created_at', 'user_detail']

    def get_user_detail(self, obj):
        return {
            'id': obj.user.id,
            'username': obj.user.username,
            'full_name': f"{obj.user.first_name} {obj.user.last_name}".strip() or obj.user.username,
            'avatar': obj.user.avatar.url if obj.user.avatar else None,
        }


class MaterialStoreMinimalSerializer(serializers.ModelSerializer):
    rating = serializers.FloatField(read_only=True)
    rating_count = serializers.SerializerMethodField()
    owner_id = serializers.IntegerField(source='owner.id', read_only=True, default=None)

    class Meta:
        model = MaterialStore
        fields = ['id', 'name', 'phone', 'location', 'rating', 'rating_count', 'owner_id']

    def get_rating_count(self, obj):
        if obj.owner:
            return obj.owner.rating_count
        return 0


class MaterialSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    store_detail = MaterialStoreMinimalSerializer(source='store', read_only=True)

    class Meta:
        model = Material
        fields = '__all__'
        # Reyting faqat `rate` action orqali hisoblanadi — to'g'ridan-to'g'ri
        # yozish (reytingni soxtalashtirish) taqiqlanadi. `status` ham
        # foydalanuvchi kiritishidan himoyalangan.
        read_only_fields = ['rating', 'rating_count', 'status']

    def validate_image(self, value):
        return validate_material_image(value)


class MaterialStoreSerializer(serializers.ModelSerializer):
    materials_count = serializers.SerializerMethodField()

    class Meta:
        model = MaterialStore
        fields = '__all__'
        # Egasi `perform_create` orqali belgilanadi; reyting esa faqat `rate`
        # action orqali — ikkalasi ham foydalanuvchi kiritishidan himoyalangan.
        # `status` (moderatsiya maydoni) ham himoyalangan.
        read_only_fields = ['rating', 'owner', 'status']

    def validate_image(self, value):
        return validate_material_image(value)

    def get_materials_count(self, obj):
        # View'da annotatsiya qilingan bo'lsa undan foydalanamiz (N+1 yo'q).
        annotated = getattr(obj, 'materials_count', None)
        if annotated is not None:
            return annotated
        return obj.materials.count()


class MaterialStoreDetailSerializer(serializers.ModelSerializer):
    materials = MaterialSerializer(many=True, read_only=True)

    class Meta:
        model = MaterialStore
        fields = '__all__'
