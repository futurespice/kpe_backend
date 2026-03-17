from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError

User = get_user_model()


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['role']  = user.role
        token['email'] = user.email
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user
        data['user'] = {
            'id':              str(user.id),
            'email':           user.email,
            'role':            user.role,
            'role_display':    user.get_role_display(),
            'first_name':      user.first_name,
            'last_name':       user.last_name,
            'patronymic':      user.patronymic,
            'faculty_id':      str(user.faculty_id)    if user.faculty_id    else None,
            'faculty_name':    user.faculty.short_name  if user.faculty       else None,
            'department_id':   str(user.department_id)  if user.department_id else None,
            'department_name': user.department.name     if user.department    else None,
        }
        return data


class UserSerializer(serializers.ModelSerializer):
    role_display    = serializers.CharField(source='get_role_display', read_only=True)
    faculty_name    = serializers.CharField(source='faculty.short_name', read_only=True, allow_null=True)
    department_name = serializers.CharField(source='department.name',    read_only=True, allow_null=True)

    class Meta:
        model  = User
        fields = (
            'id', 'email', 'role', 'role_display',
            'first_name', 'last_name', 'patronymic', 'phone_number',
            'faculty', 'faculty_name',
            'department', 'department_name',
            'is_active',
        )
        read_only_fields = ('id', 'email', 'role', 'role_display', 'faculty_name', 'department_name')


class UserCreateSerializer(serializers.ModelSerializer):
    password         = serializers.CharField(write_only=True, required=True, style={'input_type': 'password'})
    password_confirm = serializers.CharField(write_only=True, required=True, style={'input_type': 'password'})

    class Meta:
        model  = User
        fields = (
            'email', 'password', 'password_confirm',
            'role', 'first_name', 'last_name', 'patronymic', 'phone_number',
            'faculty', 'department', 'is_active',
        )

    def validate_email(self, value):
        value = value.lower().strip()
        # FIX #12: проверка exists() не является атомарной с последующим create_user.
        # При параллельных запросах оба могут пройти exists()=False, затем один
        # упадёт с IntegrityError (unique=True на поле email).
        # Основная защита — unique constraint в БД + обёртка IntegrityError в create().
        # Эта проверка даёт понятное сообщение в типичном (неконкурентном) случае.
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Пользователь с таким email уже существует.")
        return value

    def validate(self, data):
        if data['password'] != data.pop('password_confirm'):
            raise serializers.ValidationError({"password_confirm": "Пароли не совпадают."})

        temp_user = User(
            email=data.get('email', ''),
            first_name=data.get('first_name', ''),
            last_name=data.get('last_name', ''),
        )
        validate_password(data['password'], user=temp_user)
        return data

    def create(self, validated_data):
        password = validated_data.pop('password')
        # FIX #12: перехватываем IntegrityError при race condition двух параллельных
        # запросов регистрации с одинаковым email. Оба прошли validate_email,
        # но один из них упадёт на уровне БД — возвращаем понятную ошибку 400.
        try:
            return User.objects.create_user(
                email    = validated_data.pop('email'),
                password = password,
                **validated_data,
            )
        except IntegrityError as exc:
            if 'email' in str(exc).lower():
                raise serializers.ValidationError(
                    {"email": "Пользователь с таким email уже существует."}
                )
            raise


class UserUpdateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, required=False, style={'input_type': 'password'}
    )

    class Meta:
        model  = User
        fields = (
            'role', 'first_name', 'last_name', 'patronymic', 'phone_number',
            'faculty', 'department', 'is_active', 'password',
        )

    def validate_password(self, value):
        if value:
            validate_password(value, user=self.instance)
        return value

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        if password:
            instance.set_password(password)
        instance.save()
        return instance
