from decimal import Decimal
from rest_framework import serializers
from .models import KPIIndicator, KPIValue, KPIValueStatus


# Разрешённые типы для подтверждающих документов KPI
_KPI_ALLOWED_CONTENT_TYPES = {
    'application/pdf',
    'image/jpeg',
    'image/png',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
}
_KPI_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 МБ


class KPIIndicatorSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)

    weight    = serializers.DecimalField(
        max_digits=3, decimal_places=2,
        min_value=Decimal('0'),
        max_value=Decimal('1'),
    )
    max_score = serializers.DecimalField(
        max_digits=5, decimal_places=2,
        min_value=Decimal('0'),
    )

    class Meta:
        model  = KPIIndicator
        fields = (
            'id', 'name', 'description', 'max_score',
            'weight', 'category', 'category_display', 'is_active',
        )


class KPIValueSerializer(serializers.ModelSerializer):
    indicator_name = serializers.CharField(source='indicator.name',     read_only=True)
    user_name      = serializers.CharField(source='user.get_full_name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    evidence_document = serializers.FileField(required=False, allow_null=True)

    class Meta:
        model  = KPIValue
        fields = (
            'id', 'user', 'user_name', 'indicator', 'indicator_name',
            'submitted_value', 'approved_value',
            'status', 'status_display',
            'evidence_document',
            'period_month', 'period_year',
            'reviewer_comment', 'reviewed_by',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'user', 'status', 'approved_value',
            'reviewer_comment', 'reviewed_by',
            'created_at', 'updated_at',
        )

    def validate_evidence_document(self, value):
        """Валидация MIME-типа и размера загружаемого файла."""
        if value is None:
            return value
        if value.content_type not in _KPI_ALLOWED_CONTENT_TYPES:
            raise serializers.ValidationError(
                "Разрешены только: PDF, JPEG, PNG, DOC, DOCX."
            )
        if value.size > _KPI_MAX_FILE_SIZE:
            raise serializers.ValidationError(
                "Размер файла не должен превышать 10 МБ."
            )
        return value

    def validate_period_month(self, value):
        if not (1 <= value <= 12):
            raise serializers.ValidationError("Месяц должен быть от 1 до 12.")
        return value

    def validate_period_year(self, value):
        if value < 2000 or value > 2100:
            raise serializers.ValidationError("Некорректный год.")
        return value

    def validate_submitted_value(self, value):
        if value <= 0:
            raise serializers.ValidationError("Запрошенный балл должен быть больше 0.")
        return value

    def validate(self, data):
        indicator = data.get('indicator')
        submitted = data.get('submitted_value')

        if indicator and submitted and submitted > indicator.max_score:
            raise serializers.ValidationError(
                f"Запрошенный балл ({submitted}) превышает максимум "
                f"для этого критерия ({indicator.max_score})."
            )

        request = self.context.get('request')
        if request and indicator:
            period_month = data.get('period_month')
            period_year  = data.get('period_year')
            if period_month and period_year:
                if KPIValue.objects.filter(
                    user=request.user,
                    indicator=indicator,
                    period_month=period_month,
                    period_year=period_year,
                ).exists():
                    raise serializers.ValidationError(
                        "Вы уже подавали этот показатель за данный период."
                    )

        return data


class KPIValueApproveSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[KPIValueStatus.APPROVED, KPIValueStatus.REJECTED]
    )
    # MED-4 FIX: min_value изменён с 0 на 0.01.
    # Утверждение KPI с approved_value=0 создавало семантически некорректное
    # состояние: статус APPROVED, но реальный вклад в рейтинг равен нулю.
    # Это неотличимо от REJECTED по эффекту, но вводит в заблуждение
    # пользователей и искажает аналитику.
    approved_value = serializers.DecimalField(
        max_digits=5, decimal_places=2,
        required=False,
        min_value=Decimal('0.01'),
    )
    comment = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, data):
        if data['status'] == KPIValueStatus.APPROVED and 'approved_value' not in data:
            raise serializers.ValidationError(
                {"approved_value": "Для статуса APPROVED необходимо указать approved_value."}
            )
        return data
