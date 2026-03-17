from django.contrib import admin
from django.utils.html import format_html
from .models import Document, DocumentApproval, DocumentSignature, SigningKey


# ──────────────────────────────────────────────────────────────────────────────
#  Inlines
# ──────────────────────────────────────────────────────────────────────────────

class DocumentApprovalInline(admin.TabularInline):
    model           = DocumentApproval
    extra           = 0
    readonly_fields = ('stage', 'approved_by', 'approved_at', 'comment')
    can_delete      = False

    def has_add_permission(self, request, obj=None):
        return False


class DocumentSignatureInline(admin.TabularInline):
    model           = DocumentSignature
    extra           = 0
    readonly_fields = ('stage', 'signer', 'file_hash', 'verification_code',
                       'signed_at', 'has_stamped_file')
    fields          = readonly_fields
    can_delete      = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="PDF со штампами", boolean=True)
    def has_stamped_file(self, obj):
        return bool(obj.stamped_file)


# ──────────────────────────────────────────────────────────────────────────────
#  Document
# ──────────────────────────────────────────────────────────────────────────────

@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display    = ('title', 'uploaded_by', 'academic_year',
                       'approval_progress', 'is_archived', 'created_at')
    list_filter     = ('academic_year', 'is_archived')
    search_fields   = ('title', 'uploaded_by__email', 'uploaded_by__last_name')
    readonly_fields = ('id', 'academic_year', 'created_at', 'updated_at',
                       'approval_progress', 'next_pending_stage')
    inlines         = [DocumentApprovalInline, DocumentSignatureInline]

    @admin.display(description="Согласование")
    def approval_progress(self, obj):
        from .models import APPROVAL_ORDER
        approved = {a.stage for a in obj.approvals.all()}
        total    = len(APPROVAL_ORDER)
        done     = sum(1 for s in APPROVAL_ORDER if s in approved)
        color    = '#16a34a' if done == total else '#ca8a04' if done > 0 else '#dc2626'
        return format_html(
            '<span style="color:{};font-weight:600">{}/{}</span>',
            color, done, total,
        )


# ──────────────────────────────────────────────────────────────────────────────
#  DocumentApproval
# ──────────────────────────────────────────────────────────────────────────────

@admin.register(DocumentApproval)
class DocumentApprovalAdmin(admin.ModelAdmin):
    list_display    = ('document', 'stage', 'approved_by', 'approved_at')
    list_filter     = ('stage',)
    search_fields   = ('document__title', 'approved_by__email')
    readonly_fields = ('id', 'approved_at')


# ──────────────────────────────────────────────────────────────────────────────
#  DocumentSignature
# ──────────────────────────────────────────────────────────────────────────────

@admin.register(DocumentSignature)
class DocumentSignatureAdmin(admin.ModelAdmin):
    list_display    = ('document', 'stage', 'signer', 'signed_at',
                       'verification_code', 'has_stamped_file')
    list_filter     = ('stage',)
    search_fields   = ('document__title', 'signer__email', 'verification_code')
    readonly_fields = ('id', 'document', 'approval', 'signer', 'stage',
                       'file_hash', 'signature_b64', 'public_key_pem',
                       'verification_code', 'signed_at', 'verify_link')

    fieldsets = (
        ('Документ', {
            'fields': ('id', 'document', 'approval', 'stage'),
        }),
        ('Подписант', {
            'fields': ('signer', 'signed_at'),
        }),
        ('Криптография', {
            'fields': ('file_hash', 'signature_b64', 'public_key_pem'),
            'classes': ('collapse',),
        }),
        ('Верификация', {
            'fields': ('verification_code', 'verify_link', 'stamped_file'),
        }),
    )

    @admin.display(description="Ссылка верификации")
    def verify_link(self, obj):
        url = f'/api/v1/documents/verify/{obj.verification_code}/'
        return format_html('<a href="{}" target="_blank">{}</a>', url, url)

    @admin.display(description="PDF со штампами", boolean=True)
    def has_stamped_file(self, obj):
        return bool(obj.stamped_file)


# ──────────────────────────────────────────────────────────────────────────────
#  SigningKey
# ──────────────────────────────────────────────────────────────────────────────

@admin.register(SigningKey)
class SigningKeyAdmin(admin.ModelAdmin):
    list_display    = ('user', 'created_at', 'public_key_preview')
    search_fields   = ('user__email', 'user__last_name')
    readonly_fields = ('id', 'user', 'public_key_pem', 'created_at')
    # Приватный ключ НЕ показываем в admin никогда
    exclude         = ('private_key_pem',)

    @admin.display(description="Публичный ключ (начало)")
    def public_key_preview(self, obj):
        lines = obj.public_key_pem.strip().split('\n')
        # Показываем только первые 2 строки (заголовок + начало)
        preview = ' '.join(lines[1:3])[:60] + '...'
        return format_html('<code style="font-size:11px">{}</code>', preview)

    def has_add_permission(self, request):
        # Ключи создаются только автоматически при первой подписи
        return False
