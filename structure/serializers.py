from rest_framework import serializers
from .models import Faculty, Department


class DepartmentSerializer(serializers.ModelSerializer):
    faculty_name = serializers.CharField(source='faculty.name', read_only=True)

    class Meta:
        model  = Department
        fields = ('id', 'name', 'faculty', 'faculty_name')


class FacultySerializer(serializers.ModelSerializer):
    departments = DepartmentSerializer(many=True, read_only=True)

    class Meta:
        model  = Faculty
        fields = ('id', 'name', 'short_name', 'departments')


class FacultyShortSerializer(serializers.ModelSerializer):
    """Лёгкий сериализатор для дропдаунов."""
    class Meta:
        model  = Faculty
        fields = ('id', 'name', 'short_name')
