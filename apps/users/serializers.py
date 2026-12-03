from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()


class TokenPairSerializer(TokenObtainPairSerializer):
    """claim tv (token_version)"""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['tv'] = user.token_version
        return token


def normalize_email(value: str) -> str:
    return (value or '').strip().lower()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        error_messages={
            'blank': 'Пароль обязателен.',
            'required': 'Пароль обязателен.',
        },
    )
    email = serializers.EmailField(
        validators=[
            UniqueValidator(
                queryset=User.objects.all(),
                lookup='iexact',
                message='Этот email уже занят.',
            )
        ],
        error_messages={
            'invalid': 'Введите корректный email.',
            'blank': 'Email обязателен.',
            'required': 'Email обязателен.',
        },
    )

    class Meta:
        model = User
        fields = ('email', 'username', 'password')

    def validate_username(self, value):
        username = (value or '').strip()
        if not username:
            raise serializers.ValidationError('Имя не может быть пустым.')
        return username

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        user = User(email=validated_data['email'], username=validated_data.get('username', ''))
        try:
            validate_password(validated_data['password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)}) from exc
        return User.objects.create_user(
            email=validated_data['email'],
            username=validated_data.get('username', ''),
            password=validated_data['password'],
        )


class UserSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(
        error_messages={
            'invalid': 'Введите корректный email.',
            'blank': 'Email не может быть пустым.',
            'required': 'Email не может быть пустым.',
        },
    )

    class Meta:
        model = User
        fields = (
            'id',
            'email',
            'pending_email',
            'email_verified',
            'username',
            'telegram_id',
            'created_at',
            'ui_preferences',
        )
        read_only_fields = ('id', 'pending_email', 'email_verified', 'telegram_id', 'created_at')

    def validate_email(self, value):
        email = (value or '').strip().lower()
        if not email:
            raise serializers.ValidationError('Email не может быть пустым.')
        qs = User.objects.filter(email__iexact=email)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Этот email уже занят.')
        if self.instance is not None and (
            User.objects.filter(pending_email__iexact=email).exclude(pk=self.instance.pk).exists()
        ):
            raise serializers.ValidationError('Этот email уже занят.')
        return email

    def update(self, instance, validated_data):
        new_email = validated_data.pop('email', None)
        if new_email and new_email != instance.email:
            instance.pending_email = new_email
        return super().update(instance, validated_data)

    def validate_username(self, value):
        return (value or '').strip()


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(
        write_only=True,
        error_messages={
            'blank': 'Пароль обязателен.',
            'required': 'Пароль обязателен.',
        },
    )
    confirm_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value, self.context.get('user'))
        return value

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError(
                {'confirm_password': 'Новый пароль и подтверждение не совпадают.'}
            )
        return data


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return normalize_email(value)


class PasswordResetValidateSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(
        write_only=True,
        error_messages={
            'blank': 'Пароль обязателен.',
            'required': 'Пароль обязателен.',
        },
    )
    confirm_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value)
        return value

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'Пароли не совпадают.'})
        return data
