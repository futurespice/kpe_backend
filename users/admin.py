from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display   = ('email', 'last_name', 'first_name', 'role', 'faculty', 'department', 'is_active')
    list_filter    = ('role', 'faculty', 'department', 'is_active', 'is_staff')
    search_fields  = ('email', 'last_name', 'first_name', 'patronymic')
    ordering       = ('last_name', 'first_name')
    readonly_fields = ('id', 'last_login', 'date_joined')

    fieldsets = (
        (None, {'fields': ('id', 'email', 'password')}),
        ('Личные данные', {'fields': ('first_name', 'last_name', 'patronymic', 'phone_number')}),
        ('Роль и структура', {'fields': ('role', 'faculty', 'department')}),
        ('Права', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Даты', {'fields': ('last_login', 'date_joined')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'password1', 'password2', 'role',
                       'first_name', 'last_name', 'patronymic',
                       'faculty', 'department'),
        }),
    )
