from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    """Ro'yxatdan o'tish uchun minimal maydonlar.

    Majburiy faqat: `username`, `password`, `password2`. Qolgan barcha
    maydonlar (ism, familiya, telefon, email, kasb) ixtiyoriy — jarayon
    barcha foydalanuvchilar uchun sodda va qulay bo'lishi uchun.
    """

    password = serializers.CharField(write_only=True, validators=[validate_password])
    password2 = serializers.CharField(write_only=True)
    # Ixtiyoriy maydonlar — bo'sh kelsa ham qabul qilinadi.
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True)
    profession = serializers.ChoiceField(
        choices=User.PROFESSION_CHOICES, required=False, default='customer'
    )

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'phone', 'password', 'password2', 'profession']

    def validate_email(self, value):
        value = (value or '').strip()
        # `email` model darajasida unique emas — dublikat ro'yxatdan o'tishning
        # oldini olish uchun bu yerda tekshiramiz (login email orqali ishlaydi).
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Bu email allaqachon ro'yxatdan o'tgan.")
        return value

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({"password": "Parollar mos kelmadi"})
        return attrs

    def create(self, validated_data):
        validated_data.pop('password2')
        password = validated_data.pop('password')
        # `create_user` parolni xeshlaydi va email'ni normallashtiradi.
        return User.objects.create_user(password=password, **validated_data)


class PublicUserSerializer(serializers.ModelSerializer):
    """V-4: Ommaviy (autentifikatsiyasiz) ko'rinish uchun minimal serializer.

    Shaxsiy ma'lumotlar (email, telefon, messenjerlar, E2E ochiq kalit) va
    imtiyoz belgilari (is_staff/is_superuser) chiqarilmaydi.
    """
    profession_display = serializers.CharField(source='get_profession_display', read_only=True)
    initials = serializers.CharField(read_only=True)
    avatar_color = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'profession',
            'profession_display', 'avatar', 'bio', 'rating', 'rating_count',
            'is_verified', 'is_online', 'date_joined',
            'initials', 'avatar_color',
        ]


class UserSerializer(serializers.ModelSerializer):
    """Boshqa foydalanuvchilar uchun umumiy serializer.

    V-12: `is_staff`, `is_superuser` kabi xizmat maydonlari bu yerdan olib
    tashlandi (faqat o'z profili uchun `OwnUserSerializer` orqali beriladi).
    """
    profession_display = serializers.CharField(source='get_profession_display', read_only=True)
    is_admin = serializers.SerializerMethodField()
    is_super_admin = serializers.SerializerMethodField()
    initials = serializers.CharField(read_only=True)
    avatar_color = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'phone',
            'telegram', 'whatsapp', 'instagram',
            'profession', 'profession_display', 'avatar', 'bio', 'rating',
            'rating_count', 'is_verified', 'is_online', 'date_joined',
            'is_admin', 'is_super_admin', 'public_key',
            'is_subscribed', 'subscription_end',
            'initials', 'avatar_color',
        ]
        read_only_fields = [
            'rating', 'rating_count', 'is_verified', 'date_joined',
            'is_subscribed', 'subscription_end',
        ]

    def get_is_admin(self, obj):
        return bool(obj.is_admin or obj.is_staff or obj.is_super_admin or obj.is_superuser)

    def get_is_super_admin(self, obj):
        return bool(obj.is_super_admin or obj.is_superuser)


class OwnUserSerializer(UserSerializer):
    """Faqat foydalanuvchining o'z profili uchun (email, imtiyoz)."""

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + [
            'email', 'is_staff', 'is_superuser',
        ]
        # Imtiyoz maydonlari hech qachon foydalanuvchi kiritishi orqali
        # o'zgartirilmaydi (o'z-o'zini imtiyoz oshirish xavfi).
        read_only_fields = UserSerializer.Meta.read_only_fields + [
            'email', 'is_staff', 'is_superuser',
        ]


class UserProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'phone', 'telegram', 'whatsapp', 'instagram', 'bio', 'avatar', 'profession', 'public_key']


class AdminUserSerializer(serializers.ModelSerializer):
    profession_display = serializers.CharField(source='get_profession_display', read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name', 'phone',
            'profession', 'profession_display', 'avatar', 'bio', 'rating',
            'rating_count', 'is_verified', 'is_online', 'is_active',
            'is_admin', 'is_super_admin', 'date_joined', 'last_seen'
        ]
        # V-1: Imtiyozli maydonlar faqat o'qish uchun. Rol/faollikni faqat
        # SuperAdminManageAdminView orqali super admin o'zgartiradi.
        read_only_fields = [
            'id', 'username', 'rating', 'rating_count', 'is_verified',
            'is_online', 'is_active', 'is_admin', 'is_super_admin',
            'date_joined', 'last_seen',
        ]
