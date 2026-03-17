"""
documents/crypto/stamping.py
────────────────────────────
Наложение визуальных штампов с QR-кодами на PDF-документ.

Каждый штамп содержит:
  • Официальный синий блок с логотипом ОшГУ
  • QR-код → ссылка на публичную верификацию
  • ФИО и должность подписанта
  • Стадия согласования (Директор / Методсовет / Завкафедрой)
  • Дата и время подписания
  • Уникальный код верификации (UUID)

Штампы накладываются сеткой 3×2 внизу последней страницы PDF.
Если зависимости не установлены — PDF возвращается без изменений (graceful).

Зависимости: reportlab, qrcode[pil], Pillow, pypdf
"""

import io
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as rl_canvas
    import qrcode
    from PIL import Image as PILImage
    import pypdf
    STAMPING_AVAILABLE = True
except ImportError as _e:
    STAMPING_AVAILABLE = False
    logger.warning(
        'PDF stamping unavailable: %s. '
        'Install: pip install reportlab "qrcode[pil]" Pillow pypdf',
        _e,
    )


# ──────────────────────────────────────────────────────────────────────────────
#  Конфигурация
# ──────────────────────────────────────────────────────────────────────────────

STAMP_BLUE     = '#1a3a6e'
STAMP_LIGHT_BG = '#e8eef7'

def _get_verify_url_base() -> str:
    """
    Читает базовый URL верификации из Django settings.
    Если Django не инициализирован — возвращает дефолт.
    """
    try:
        from django.conf import settings
        return getattr(settings, 'DOCUMENT_VERIFY_URL_BASE', 'https://kpi.oshsu.kg/verify/')
    except Exception:
        return 'https://kpi.oshsu.kg/verify/'


# ──────────────────────────────────────────────────────────────────────────────
#  QR-код
# ──────────────────────────────────────────────────────────────────────────────

def _build_qr_image_reader(verification_code: str, size_px: int = 120):
    """
    Строит QR-код и возвращает reportlab.lib.utils.ImageReader.
    """
    url = f"{_get_verify_url_base()}{verification_code}"
    qr  = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=3,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)

    pil_img = qr.make_image(fill_color='black', back_color='white').convert('RGB')
    pil_img = pil_img.resize((size_px, size_px), PILImage.LANCZOS)

    buf = io.BytesIO()
    pil_img.save(buf, format='PNG')
    buf.seek(0)
    return ImageReader(buf)


# ──────────────────────────────────────────────────────────────────────────────
#  Рисование одного штампа
# ──────────────────────────────────────────────────────────────────────────────

def _draw_stamp(
    c,
    x: float,
    y: float,
    signer_name: str,
    signer_role: str,
    stage_label: str,
    signed_at: datetime,
    verification_code: str,
    stamp_w: float = 185,
    stamp_h: float = 108,
) -> None:
    """
    Рисует один штамп на canvas ReportLab.

    Структура блока (pt, 1pt ≈ 0.35mm):
    ┌─────────────────────────────────────┐  ← синяя шапка 16pt
    │       ОшГУ — Цифровой документ      │
    ├────────┬────────────────────────────┤
    │        │ Стадия: Директор           │
    │ [QR]  │ Подписал: Иванов И.И.      │
    │        │ Должность: Ректор          │
    │        │ Дата: 14.03.2026 09:41     │
    │        │ Код: abc12345...           │
    ├────────┴────────────────────────────┤
    │  kpi.oshsu.kg/verify/abc12345...    │  ← футер 12pt
    └─────────────────────────────────────┘
    """
    BLUE  = HexColor(STAMP_BLUE)
    LIGHT = HexColor(STAMP_LIGHT_BG)
    HDR_H = 16    # высота шапки
    FTR_H = 12    # высота футера
    QR_SZ = 58    # размер QR (pt)
    PAD   = 5     # отступ

    # 1. Фон + обводка всего блока
    c.setFillColor(LIGHT)
    c.setStrokeColor(BLUE)
    c.setLineWidth(1.2)
    c.roundRect(x, y, stamp_w, stamp_h, radius=4, fill=1, stroke=1)

    # 2. Синяя шапка (поверх фона, закрывает верхние скруглённые углы)
    c.setFillColor(BLUE)
    # Рисуем чуть шире и выше чтобы перекрыть roundRect углы
    c.rect(x + 1, y + stamp_h - HDR_H, stamp_w - 2, HDR_H - 1, fill=1, stroke=0)
    c.setFillColor(white)
    c.setFont('Helvetica-Bold', 7)
    c.drawCentredString(
        x + stamp_w / 2,
        y + stamp_h - HDR_H + 5,
        '\u041e\u0448\u0413\u0423 \u2014 \u0426\u0438\u0444\u0440\u043e\u0432\u043e\u0439 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442',  # ОшГУ — Цифровой документ
    )

    # 3. QR-код
    try:
        qr_reader = _build_qr_image_reader(str(verification_code), size_px=QR_SZ * 2)
        c.drawImage(
            qr_reader,
            x + PAD,
            y + FTR_H + PAD,
            width=QR_SZ,
            height=QR_SZ,
            preserveAspectRatio=True,
            mask='auto',
        )
    except Exception as exc:
        logger.warning('QR render failed: %s', exc)
        # fallback: рисуем заглушку
        c.setFillColor(HexColor('#cccccc'))
        c.rect(x + PAD, y + FTR_H + PAD, QR_SZ, QR_SZ, fill=1, stroke=0)
        c.setFillColor(BLUE)
        c.setFont('Helvetica', 5)
        c.drawCentredString(x + PAD + QR_SZ / 2, y + FTR_H + PAD + QR_SZ / 2, 'QR')

    # 4. Текстовые строки справа от QR
    TEXT_X  = x + QR_SZ + PAD * 3
    line_h  = 10.5
    start_y = y + stamp_h - HDR_H - PAD - 8

    c.setFillColor(BLUE)
    lines = [
        ('Helvetica-Bold', 7,   f'Стадия: {stage_label}'),
        ('Helvetica',      6.5, f'Подписал: {signer_name}'),
        ('Helvetica',      6.5, f'Должность: {signer_role}'),
        ('Helvetica',      6.5, f'Дата: {signed_at.strftime("%d.%m.%Y %H:%M")}'),
        ('Helvetica',      5.5, f'Код: {str(verification_code)[:24]}'),
    ]
    cur_y = start_y
    for font, size, text in lines:
        c.setFont(font, size)
        c.drawString(TEXT_X, cur_y, text[:42])  # обрезаем если не помещается
        cur_y -= line_h

    # 5. Футер — URL для верификации
    c.setFont('Helvetica', 5)
    c.setFillColor(BLUE)
    short_code = str(verification_code).replace('-', '')[:12]
    c.drawCentredString(
        x + stamp_w / 2,
        y + 3,
        f'Проверить: {_get_verify_url_base().rstrip("/").split("//")[-1]}/{short_code}',
    )


# ──────────────────────────────────────────────────────────────────────────────
#  Публичный API: stamp_pdf
# ──────────────────────────────────────────────────────────────────────────────

def stamp_pdf(original_pdf_bytes: bytes, stamps: list[dict]) -> bytes:
    """
    Накладывает список штампов на последнюю страницу PDF.

    Args:
        original_pdf_bytes: Исходный PDF в байтах.
        stamps: Список dict с ключами:
            signer_name       (str)      — ФИО подписанта
            signer_role       (str)      — должность
            stage_label       (str)      — название стадии
            signed_at         (datetime) — дата/время подписания
            verification_code (str)      — UUID верификации

    Returns:
        Новый PDF со штампами (bytes).
        При любой ошибке / отсутствии зависимостей — оригинал без изменений.
    """
    if not STAMPING_AVAILABLE:
        return original_pdf_bytes

    if not stamps or not original_pdf_bytes:
        return original_pdf_bytes

    STAMP_W  = 185
    STAMP_H  = 108
    MARGIN   = 8
    COLS     = 3
    MAX_ROWS = 2   # максимум 6 штампов

    # ── Строим overlay-страницу ────────────────────────────────────────────
    overlay_buf = io.BytesIO()
    c = rl_canvas.Canvas(overlay_buf, pagesize=A4)

    for i, stamp in enumerate(stamps[:COLS * MAX_ROWS]):
        col = i % COLS
        row = i // COLS
        sx  = MARGIN + col * (STAMP_W + MARGIN)
        sy  = MARGIN + row * (STAMP_H + MARGIN)

        _draw_stamp(
            c=c,
            x=sx,
            y=sy,
            signer_name=stamp.get('signer_name', ''),
            signer_role=stamp.get('signer_role', ''),
            stage_label=stamp.get('stage_label', ''),
            signed_at=stamp.get('signed_at', datetime.now()),
            verification_code=stamp.get('verification_code', ''),
            stamp_w=STAMP_W,
            stamp_h=STAMP_H,
        )

    c.save()
    overlay_buf.seek(0)

    # ── Merge overlay с оригиналом ─────────────────────────────────────────
    try:
        original_reader = pypdf.PdfReader(io.BytesIO(original_pdf_bytes))
        overlay_reader  = pypdf.PdfReader(overlay_buf)
        writer          = pypdf.PdfWriter()

        for page in original_reader.pages:
            writer.add_page(page)

        # Штампы накладываются поверх содержимого последней страницы
        writer.pages[-1].merge_page(overlay_reader.pages[0])

        out = io.BytesIO()
        writer.write(out)
        result = out.getvalue()

        if not result:
            raise ValueError('PdfWriter вернул пустой результат.')

        return result

    except Exception as exc:
        logger.error('PDF stamp merge failed: %s', exc, exc_info=True)
        return original_pdf_bytes   # безопасный fallback


# ──────────────────────────────────────────────────────────────────────────────
#  Диагностика зависимостей
# ──────────────────────────────────────────────────────────────────────────────

def check_stamping_deps() -> dict:
    """Возвращает dict со статусом каждой зависимости для /documents/crypto-status/."""
    deps = {
        'cryptography': False,
        'reportlab':    False,
        'qrcode':       False,
        'Pillow':       False,
        'pypdf':        False,
    }
    for pkg, key in [
        ('cryptography', 'cryptography'),
        ('reportlab',    'reportlab'),
        ('qrcode',       'qrcode'),
        ('PIL',          'Pillow'),
        ('pypdf',        'pypdf'),
    ]:
        try:
            __import__(pkg)
            deps[key] = True
        except ImportError:
            pass

    deps['all_ok'] = all(deps.values())
    return deps
