from django.contrib import admin
from .models import KPIIndicator, KPIValue


@admin.register(KPIIndicator)
class KPIIndicatorAdmin(admin.ModelAdmin):
    list_display  = ('name', 'category', 'max_score', 'weight', 'is_active')
    list_filter   = ('category', 'is_active')
    search_fields = ('name',)
    readonly_fields = ('id',)


@admin.register(KPIValue)
class KPIValueAdmin(admin.ModelAdmin):
    list_display  = ('user', 'indicator', 'submitted_value', 'approved_value',
                     'status', 'period_month', 'period_year', 'reviewed_by')
    list_filter   = ('status', 'period_year', 'indicator__category')
    search_fields = ('user__last_name', 'user__email', 'indicator__name')
    readonly_fields = ('id', 'created_at', 'updated_at')
    raw_id_fields   = ('user', 'indicator', 'reviewed_by')
