from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

User = get_user_model()


def normalize_email(value: str) -> str:
    return (value or '').strip().lower()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        error_messages={
            'min_length': 'Пароль должен быть не менее 8 символов.',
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

    def create(self, validated_data):
        user = User.objects.create_user(
            email=validated_data['email'],
            username=validated_data.get('username', ''),
            password=validated_data['password'],
        )
        return user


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
            'username',
            'telegram_id',
            'created_at',
            'ui_preferences',
        )
        read_only_fields = ('id', 'pending_email', 'telegram_id', 'created_at')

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
        username = (value or '').strip()
        if not username:
            raise serializers.ValidationError('Имя не может быть пустым.')
        return username


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
        error_messages={
            'min_length': 'Пароль должен быть не менее 8 символов.',
            'blank': 'Пароль обязателен.',
            'required': 'Пароль обязателен.',
        },
    )
    confirm_password = serializers.CharField(write_only=True)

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
        min_length=8,
        write_only=True,
        error_messages={
            'min_length': 'Пароль должен быть не менее 8 символов.',
            'blank': 'Пароль обязателен.',
            'required': 'Пароль обязателен.',
        },
    )
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'Пароли не совпадают.'})
        return data
