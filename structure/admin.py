from django.contrib import admin
from .models import Faculty, Department


class DepartmentInline(admin.TabularInline):
    model  = Department
    extra  = 1


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display  = ('name', 'short_name')
    search_fields = ('name', 'short_name')
    inlines       = [DepartmentInline]


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display  = ('name', 'faculty')
    list_filter   = ('faculty',)
    search_fields = ('name',)
