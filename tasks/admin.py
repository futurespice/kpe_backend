from django.contrib import admin
from .models import Task, TaskRouting


class TaskRoutingInline(admin.TabularInline):
    model         = TaskRouting
    extra         = 0
    readonly_fields = ('id', 'sender', 'recipient', 'status', 'assigned_at', 'completed_at')
    can_delete    = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display   = ('title', 'creator', 'deadline', 'is_global', 'created_at')
    list_filter    = ('is_global',)
    search_fields  = ('title', 'creator__email', 'creator__last_name')
    readonly_fields = ('id', 'created_at', 'updated_at')
    inlines        = [TaskRoutingInline]


@admin.register(TaskRouting)
class TaskRoutingAdmin(admin.ModelAdmin):
    list_display  = ('task', 'sender', 'recipient', 'status', 'assigned_at', 'completed_at')
    list_filter   = ('status',)
    search_fields = ('task__title', 'recipient__email', 'sender__email')
    readonly_fields = ('id', 'assigned_at')
    raw_id_fields   = ('task', 'sender', 'recipient', 'parent_route')
