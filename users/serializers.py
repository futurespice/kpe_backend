from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError

User = get_user_model()

_PASSWORD_MAX_LENGTH = 128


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


def _validate_faculty_department(data):
    """
    MED-3 FIX: кросс-валидация faculty ↔ department.
    Django хранит оба FK независимо, поэтому можно создать пользователя с
    faculty=IT_факультет и department=bio_кафедра (принадлежащей другому факультету).
    Это ломает фильтрацию пользователей и всю аналитику по кафедрам/факультетам.
    """
    faculty    = data.get('faculty')
    department = data.get('department')
    if faculty and department and department.faculty_id != faculty.pk:
        raise serializers.ValidationError({
            "department": (
                f"Кафедра «{department.name}» не принадлежит факультету «{faculty.name}». "
                "Выберите кафедру из списка выбранного факультета."
            )
        })


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, required=True,
        max_length=_PASSWORD_MAX_LENGTH,
        style={'input_type': 'password'},
    )
    password_confirm = serializers.CharField(
        write_only=True, required=True,
        max_length=_PASSWORD_MAX_LENGTH,
        style={'input_type': 'password'},
    )

    class Meta:
        model  = User
        fields = (
            'email', 'password', 'password_confirm',
            'role', 'first_name', 'last_name', 'patronymic', 'phone_number',
            'faculty', 'department', 'is_active',
        )

    def validate_email(self, value):
        value = value.lower().strip()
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

        # MED-3 FIX: кросс-валидация faculty ↔ department
        _validate_faculty_department(data)

        return data

    def create(self, validated_data):
        password = validated_data.pop('password')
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
    """Сериализатор обновления пользователя для ADMIN."""
    password = serializers.CharField(
        write_only=True, required=False,
        max_length=_PASSWORD_MAX_LENGTH,
        style={'input_type': 'password'},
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

    def validate(self, data):
        # MED-3 FIX: кросс-валидация при обновлении.
        # При partial_update нужно взять текущие значения из instance,
        # если поле не передано в запросе.
        faculty    = data.get('faculty',    self.instance.faculty    if self.instance else None)
        department = data.get('department', self.instance.department if self.instance else None)
        _validate_faculty_department({'faculty': faculty, 'department': department})
        return data

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class UserSelfUpdateSerializer(serializers.ModelSerializer):
    """
    LOW-7: Сериализатор для самообновления профиля обычным пользователем.
    Позволяет изменить только безопасные поля — имя, отчество, номер телефона.
    Роль, факультет, кафедру и статус может менять только ADMIN.
    """
    class Meta:
        model  = User
        fields = ('first_name', 'last_name', 'patronymic', 'phone_number')

    def update(self, instance, validated_data):
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save(update_fields=list(validated_data.keys()))
        return instance
