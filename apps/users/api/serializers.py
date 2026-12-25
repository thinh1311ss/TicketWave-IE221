from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.users.models import User


def validate_normalized_username(value, instance=None):
    """Ensure Unicode-normalized usernames remain unique before DB insert."""
    normalized = User.normalize_username(value)
    qs = User.objects.filter(username=normalized)
    if instance is not None:
        qs = qs.exclude(pk=instance.pk)
    if qs.exists():
        raise serializers.ValidationError('A user with that username already exists.')
    return normalized


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'password', 'first_name', 'last_name', 'phone_number')

    def validate_username(self, value):
        return validate_normalized_username(value)

    def create(self, validated_data):
        # Public registration always creates a customer.
        try:
            return User.objects.create_user(role=User.Role.CUSTOMER, **validated_data)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {'username': 'A user with that username already exists.'}
            ) from exc

class MeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name', 'phone_number', 'role')
        read_only_fields = ('id','username','role')

class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=False,
        validators=[validate_password],
    )

    class Meta:
        model = User
        fields = (
            'id', 'username', 'email', 'password', 'first_name', 'last_name',
            'phone_number', 'role', 'is_active',
        )

    def validate_username(self, value):
        return validate_normalized_username(value, instance=self.instance)

    def validate(self, attrs):
        if self.instance is None and 'password' not in attrs:
            raise serializers.ValidationError({'password': 'A password is required for new accounts.'})
        return attrs

    def create(self, validated_data):
        try:
            return User.objects.create_user(**validated_data)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {'username': 'A user with that username already exists.'}
            ) from exc

    def update(self, instance, validated_data):
        # Omit the password to keep the current hash.
        password = validated_data.pop('password', None)
        if password is not None:
            instance.set_password(password)
        try:
            return super().update(instance, validated_data)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {'username': 'A user with that username already exists.'}
            ) from exc

class LoginSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['role'] = user.role
        token['username'] = user.username
        return token
