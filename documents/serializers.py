from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from drf_spectacular.types import OpenApiTypes
from .models import Document, DocumentApproval, DocumentSignature, APPROVAL_ORDER


class DocumentApprovalSerializer(serializers.ModelSerializer):
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True)
    stage_display    = serializers.CharField(source='get_stage_display',          read_only=True)

    class Meta:
        model  = DocumentApproval
        fields = ('id', 'stage', 'stage_display', 'approved_by', 'approved_by_name',
                  'approved_at', 'comment')
        read_only_fields = fields


class DocumentSignatureSerializer(serializers.ModelSerializer):
    signer_name      = serializers.CharField(source='signer.get_full_name',   read_only=True)
    signer_role      = serializers.CharField(source='signer.get_role_display', read_only=True)
    stage_display    = serializers.CharField(source='get_stage_display',       read_only=True)
    verify_url       = serializers.SerializerMethodField()
    stamped_file_url = serializers.SerializerMethodField()

    class Meta:
        model  = DocumentSignature
        fields = (
            'id', 'stage', 'stage_display',
            'signer', 'signer_name', 'signer_role',
            'file_hash', 'verification_code',
            'signed_at', 'verify_url', 'stamped_file_url',
            'public_key_pem',
        )
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.URI)
    def get_verify_url(self, obj) -> str:
        request = self.context.get('request')
        path    = f'/api/v1/documents/verify/{obj.verification_code}/'
        return request.build_absolute_uri(path) if request else path

    @extend_schema_field(OpenApiTypes.URI)
    def get_stamped_file_url(self, obj):
        if not obj.stamped_file:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.stamped_file.url) if request else obj.stamped_file.url


class DocumentSerializer(serializers.ModelSerializer):
    uploaded_by_name   = serializers.CharField(source='uploaded_by.get_full_name', read_only=True)
    is_fully_approved  = serializers.BooleanField(read_only=True)
    next_pending_stage = serializers.CharField(read_only=True, allow_null=True)
    stages             = serializers.SerializerMethodField()
    approvals          = DocumentApprovalSerializer(many=True, read_only=True)
    signatures         = DocumentSignatureSerializer(many=True, read_only=True)

    class Meta:
        model  = Document
        fields = (
            'id', 'title', 'file', 'description',
            'uploaded_by', 'uploaded_by_name',
            'academic_year', 'is_archived',
            'is_fully_approved', 'next_pending_stage',
            'stages', 'approvals', 'signatures',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'uploaded_by', 'academic_year',
            'is_fully_approved', 'next_pending_stage',
            'stages', 'approvals', 'signatures',
            'created_at', 'updated_at',
        )

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_stages(self, obj) -> list:
        """
        Возвращает список стадий согласования с актуальными статусами.
        BUG FIX: добавлен @extend_schema_field чтобы убрать Swagger warning
        'unable to resolve type hint for function get_stages'.
        """
        from .models import ApprovalStage

        sig_map    = {s.stage: s for s in obj.signatures.all()}
        status_map = obj.approval_status

        return [
            {
                'stage':             stage,
                'stage_display':     ApprovalStage(stage).label,
                'approved':          status_map[stage]['approved'],
                'approved_by':       status_map[stage]['approved_by'],
                'approved_at':       status_map[stage]['approved_at'],
                'verification_code': str(sig_map[stage].verification_code) if stage in sig_map else None,
                'digitally_signed':  stage in sig_map,
            }
            for stage in APPROVAL_ORDER
        ]


class DocumentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Document
        fields = ('title', 'file', 'description')

    def validate_file(self, value):
        ALLOWED = {
            'application/pdf',
            'image/jpeg',
            'image/png',
            'application/msword',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        }
        if value.content_type not in ALLOWED:
            raise serializers.ValidationError("Разрешены только: PDF, JPEG, PNG, DOC, DOCX.")
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Размер файла не должен превышать 10 МБ.")
        return value


class DocumentApproveSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, default='')


class VerificationResultSerializer(serializers.Serializer):
    """Только для документации Swagger."""
    valid   = serializers.BooleanField()
    status  = serializers.CharField()
    message = serializers.CharField()
