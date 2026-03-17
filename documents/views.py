from rest_framework import viewsets, status, mixins
from rest_framework.decorators import action, api_view, permission_classes as perm_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend
from django.core.files.base import ContentFile
from django.db import transaction
from drf_spectacular.utils import extend_schema, OpenApiTypes
import logging

from .models import (
    Document, DocumentApproval, DocumentSignature, SigningKey,
    APPROVAL_ORDER, STAGE_ALLOWED_ROLES,
    get_current_academic_year,
)
from .serializers import (
    DocumentSerializer,
    DocumentCreateSerializer,
    DocumentApproveSerializer,
    DocumentSignatureSerializer,
)
from .crypto.signing import (
    generate_key_pair,
    compute_file_hash,
    sign_document,
    verify_document_signature,
    CRYPTO_AVAILABLE,
)
from .crypto.stamping import stamp_pdf, check_stamping_deps, STAMPING_AVAILABLE
from .crypto.key_encryption import encrypt_private_key

logger = logging.getLogger(__name__)


def _fetch_document(pk):
    return (
        Document.objects
        .prefetch_related('approvals__approved_by', 'signatures__signer')
        .get(pk=pk)
    )


def _get_or_create_signing_key(user) -> SigningKey:
    """
    Возвращает существующий ключ подписи или создаёт новый.
    Приватный ключ шифруется Fernet перед сохранением в БД.
    """
    try:
        return SigningKey.objects.get(user=user)
    except SigningKey.DoesNotExist:
        pass

    private_pem, public_pem = generate_key_pair()
    encrypted_private_pem   = encrypt_private_key(private_pem)

    signing_key, _ = SigningKey.objects.get_or_create(
        user=user,
        defaults={
            'private_key_pem': encrypted_private_pem,
            'public_key_pem':  public_pem,
        },
    )
    return signing_key


def _rebuild_stamped_pdf(document: Document) -> None:
    if not STAMPING_AVAILABLE:
        return

    # FIX #7: используем контекстный менеджер — дескриптор закроется даже при исключении
    try:
        with document.file.open('rb') as f:
            original_bytes = f.read()
    except Exception as e:
        logger.error(f"Cannot read document file for stamping: {e}")
        return

    signatures = list(
        document.signatures.select_related('signer').order_by('signed_at')
    )
    if not signatures:
        return

    stamps = [
        {
            'signer_name':       sig.signer.get_full_name(),
            'signer_role':       sig.signer.get_role_display(),
            'stage_label':       sig.get_stage_display(),
            'signed_at':         sig.signed_at,
            'verification_code': str(sig.verification_code),
        }
        for sig in signatures
    ]

    stamped_bytes = stamp_pdf(original_bytes, stamps)
    last_sig      = signatures[-1]
    filename      = f"signed_{document.id}_{len(signatures)}.pdf"
    last_sig.stamped_file.save(filename, ContentFile(stamped_bytes), save=True)


class DocumentViewSet(
    viewsets.GenericViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
):
    queryset = (
        Document.objects
        .prefetch_related('approvals__approved_by', 'signatures__signer')
        .all()
    )
    serializer_class   = DocumentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes     = [MultiPartParser, FormParser, JSONParser]
    filter_backends    = [DjangoFilterBackend]
    filterset_fields   = ['academic_year']

    def get_queryset(self):
        user = self.request.user
        qs   = super().get_queryset()

        archive_param       = self.request.query_params.get('archive', '').lower()
        academic_year_param = self.request.query_params.get('academic_year')

        if archive_param in ('true', '1'):
            qs = qs.exclude(academic_year=get_current_academic_year())
        elif not academic_year_param:
            qs = qs.filter(academic_year=get_current_academic_year())

        if user.role == 'TEACHER':
            qs = qs.filter(uploaded_by=user)
        elif user.role == 'HEAD_OF_DEPT' and user.department:
            qs = qs.filter(uploaded_by__department=user.department)
        elif user.role == 'DEAN' and user.faculty:
            qs = qs.filter(uploaded_by__faculty=user.faculty)

        return qs.order_by('-created_at')

    def get_serializer_class(self):
        if self.action == 'create':
            return DocumentCreateSerializer
        return DocumentSerializer

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)

    @action(detail=True, methods=['post'], url_path='approve')
    def approve(self, request, pk=None):
        # FIX #4: select_for_update() блокирует строку документа на время транзакции.
        # Два одновременных запроса на согласование одного документа теперь
        # выполняются последовательно, а не параллельно. Второй запрос повторно
        # проверит is_fully_approved и получит 400 вместо IntegrityError → 500.
        try:
            with transaction.atomic():
                document = Document.objects.select_for_update().prefetch_related(
                    'approvals__approved_by', 'signatures__signer'
                ).get(pk=pk)

                if document.is_fully_approved:
                    return Response(
                        {"detail": "Документ уже полностью согласован."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                next_stage    = document.next_pending_stage
                allowed_roles = STAGE_ALLOWED_ROLES.get(next_stage, [])

                if request.user.role not in allowed_roles:
                    from .models import ApprovalStage
                    return Response(
                        {"detail": (
                            f"Следующая стадия: «{ApprovalStage(next_stage).label}». "
                            f"Ваша роль ({request.user.get_role_display()}) не может её утверждать."
                        )},
                        status=status.HTTP_403_FORBIDDEN,
                    )

                if next_stage == 'HEAD_OF_DEPT' and request.user.role == 'HEAD_OF_DEPT':
                    if (not request.user.department or
                            document.uploaded_by.department != request.user.department):
                        return Response(
                            {"detail": "Вы можете утверждать только документы своей кафедры."},
                            status=status.HTTP_403_FORBIDDEN,
                        )

                serializer = DocumentApproveSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)

                approval = DocumentApproval.objects.create(
                    document    = document,
                    stage       = next_stage,
                    approved_by = request.user,
                    comment     = serializer.validated_data.get('comment', ''),
                )

                if CRYPTO_AVAILABLE:
                    signing_key = _get_or_create_signing_key(request.user)

                    # FIX #7: контекстный менеджер — файл закроется при любом исходе
                    with document.file.open('rb') as f:
                        file_bytes = f.read()

                    file_hash = compute_file_hash(file_bytes)
                    signature = sign_document(file_hash, signing_key.get_private_key_pem())

                    DocumentSignature.objects.create(
                        document       = document,
                        approval       = approval,
                        signer         = request.user,
                        stage          = next_stage,
                        file_hash      = file_hash,
                        signature_b64  = signature,
                        public_key_pem = signing_key.public_key_pem,
                    )
                else:
                    logger.warning(
                        f"cryptography не установлена — документ {document.pk} "
                        f"согласован без цифровой подписи."
                    )

                # Инвалидируем cached_property после создания нового согласования
                document.invalidate_approvals_cache()

        except Document.DoesNotExist:
            return Response({"detail": "Документ не найден."}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Approve failed for document {pk}: {e}", exc_info=True)
            return Response(
                {"detail": "Ошибка при согласовании документа. Попробуйте снова."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # PDF stamping — вне транзакции, чтобы не держать SELECT FOR UPDATE
        try:
            fresh = _fetch_document(pk)
            _rebuild_stamped_pdf(fresh)
        except Exception as e:
            logger.error(f"PDF stamping failed for document {pk}: {e}", exc_info=True)

        fresh = _fetch_document(pk)
        return Response(
            DocumentSerializer(fresh, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['get'], url_path='signatures')
    def signatures(self, request, pk=None):
        document = self.get_object()
        sigs     = document.signatures.select_related('signer').order_by('signed_at')
        return Response(
            DocumentSignatureSerializer(sigs, many=True, context={'request': request}).data
        )

    @action(detail=True, methods=['get'], url_path='stamped')
    def stamped(self, request, pk=None):
        document = self.get_object()
        if not document.is_fully_approved:
            return Response(
                {"detail": "Документ ещё не полностью согласован."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        last_sig = document.signatures.order_by('signed_at').last()
        if not last_sig or not last_sig.stamped_file:
            return Response(
                {"detail": "Штамп ещё не сгенерирован."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({
            'stamped_file_url': request.build_absolute_uri(last_sig.stamped_file.url),
            'signed_at':        last_sig.signed_at,
            'signatures_count': document.signatures.count(),
        })

    @action(detail=True, methods=['post'], url_path='archive')
    def archive(self, request, pk=None):
        document      = self.get_object()
        MANAGER_ROLES = {'HEAD_OF_DEPT', 'DEAN', 'VICE_RECTOR', 'RECTOR', 'ADMIN'}
        if document.uploaded_by != request.user and request.user.role not in MANAGER_ROLES:
            return Response({"detail": "Нет прав."}, status=status.HTTP_403_FORBIDDEN)
        if document.is_archived:
            return Response({"detail": "Уже в архиве."}, status=status.HTTP_400_BAD_REQUEST)
        document.is_archived = True
        document.save(update_fields=['is_archived', 'updated_at'])
        return Response({"detail": "Перемещён в архив."})

    @action(detail=True, methods=['post'], url_path='unarchive')
    def unarchive(self, request, pk=None):
        document      = self.get_object()
        MANAGER_ROLES = {'HEAD_OF_DEPT', 'DEAN', 'VICE_RECTOR', 'RECTOR', 'ADMIN'}
        if document.uploaded_by != request.user and request.user.role not in MANAGER_ROLES:
            return Response({"detail": "Нет прав."}, status=status.HTTP_403_FORBIDDEN)
        if not document.is_archived:
            return Response({"detail": "Не в архиве."}, status=status.HTTP_400_BAD_REQUEST)
        document.is_archived = False
        document.save(update_fields=['is_archived', 'updated_at'])
        return Response({"detail": "Возвращён из архива."})


@extend_schema(
    responses={200: OpenApiTypes.OBJECT},
    summary='Публичная верификация документа по QR-коду (без авторизации)',
)
@api_view(['GET'])
@perm_classes([AllowAny])
def verify_document(request, verification_code):
    try:
        sig = (
            DocumentSignature.objects
            .select_related('document', 'document__uploaded_by', 'signer')
            .get(verification_code=verification_code)
        )
    except DocumentSignature.DoesNotExist:
        return Response(
            {'valid': False, 'status': 'NOT_FOUND',
             'message': 'Документ с указанным кодом верификации не найден.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    # FIX #7: контекстный менеджер — файл закроется при любом исходе
    try:
        with sig.document.file.open('rb') as f:
            current_bytes = f.read()
        current_hash = compute_file_hash(current_bytes)
    except Exception as e:
        logger.error(f"Cannot read file for verification {verification_code}: {e}")
        return Response(
            {'valid': False, 'status': 'FILE_ERROR',
             'message': 'Не удалось прочитать файл документа.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    hash_match = (current_hash == sig.file_hash)
    sig_valid  = verify_document_signature(sig.file_hash, sig.signature_b64, sig.public_key_pem)
    overall    = hash_match and sig_valid

    return Response({
        'valid':   overall,
        'status':  'VALID' if overall else 'TAMPERED',
        'message': (
            'Документ подлинный. Цифровая подпись действительна.'
            if overall else
            'ВНИМАНИЕ: Документ был изменён после подписания или подпись повреждена!'
        ),
        'document': {
            'title':         sig.document.title,
            'academic_year': sig.document.academic_year,
            'uploaded_by':   sig.document.uploaded_by.get_full_name(),
        },
        'signature': {
            'stage':       sig.stage,
            'stage_label': sig.get_stage_display(),
            'signer':      sig.signer.get_full_name(),
            'signer_role': sig.signer.get_role_display(),
            'signed_at':   sig.signed_at,
        },
        'integrity': {
            'hash_match':      hash_match,
            'signature_valid': sig_valid,
        },
    })


@extend_schema(
    responses={200: OpenApiTypes.OBJECT},
    summary='Диагностика крипто-зависимостей (только ADMIN)',
)
@api_view(['GET'])
@perm_classes([IsAuthenticated])
def crypto_status(request):
    if request.user.role != 'ADMIN':
        return Response({"detail": "Только для администраторов."}, status=status.HTTP_403_FORBIDDEN)

    deps = check_stamping_deps()
    return Response({
        'stamping_available': STAMPING_AVAILABLE,
        'crypto_available':   CRYPTO_AVAILABLE,
        'dependencies':       deps,
        'install_command': (
            'pip install cryptography Pillow "qrcode[pil]" reportlab pypdf'
            if not deps.get('all_ok') else None
        ),
    })
