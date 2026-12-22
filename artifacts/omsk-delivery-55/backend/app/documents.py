from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


class QRCodeFlowable(Flowable):
    def __init__(self, value: str, size_mm: int = 17):
        super().__init__()
        self.size = size_mm * mm
        self.drawing = Drawing(self.size, self.size)
        self.code = QrCodeWidget(value, barBorder=1, barLevel="M")
        self.code.barWidth = self.size
        self.code.barHeight = self.size
        self.drawing.add(self.code)

    def wrap(self, available_width, available_height):
        return self.size, self.size

    def draw(self):
        renderPDF.draw(self.drawing, self.canv, 0, 0)


def _register_fonts() -> tuple[str, str]:
    regular_name = "OmskSans"
    bold_name = "OmskSansBold"
    if regular_name in pdfmetrics.getRegisteredFontNames():
        return regular_name, bold_name
    regular_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
    ]
    bold_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    ]
    regular = next((path for path in regular_candidates if path.exists()), None)
    bold = next((path for path in bold_candidates if path.exists()), None)
    if not regular or not bold:
        raise RuntimeError("Для PDF с кириллицей установите шрифты DejaVu Sans.")
    pdfmetrics.registerFont(TTFont(regular_name, str(regular)))
    pdfmetrics.registerFont(TTFont(bold_name, str(bold)))
    return regular_name, bold_name


def _styles():
    regular, bold = _register_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "OmskTitle",
            parent=base["Title"],
            fontName=bold,
            fontSize=19,
            leading=23,
            textColor=colors.HexColor("#173f43"),
            alignment=TA_LEFT,
            spaceAfter=6,
        ),
        "subtitle": ParagraphStyle(
            "OmskSubtitle",
            parent=base["Normal"],
            fontName=regular,
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#60716c"),
            spaceAfter=10,
        ),
        "body": ParagraphStyle(
            "OmskBody",
            parent=base["Normal"],
            fontName=regular,
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#263638"),
        ),
        "small": ParagraphStyle(
            "OmskSmall",
            parent=base["Normal"],
            fontName=regular,
            fontSize=7,
            leading=9,
            textColor=colors.HexColor("#4c5b58"),
        ),
        "center": ParagraphStyle(
            "OmskCenter",
            parent=base["Normal"],
            fontName=regular,
            fontSize=8,
            leading=10,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#263638"),
        ),
    }


def _paragraph(value: object, style: ParagraphStyle) -> Paragraph:
    safe = str(value or "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(safe.replace("\n", "<br/>"), style)


def _qr_image(data: str, size_mm: int = 17) -> QRCodeFlowable:
    return QRCodeFlowable(data, size_mm)


def _base_table_style() -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eee8")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#183f40")),
            ("FONTNAME", (0, 0), (-1, 0), "OmskSansBold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d3ddd6")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
    )


def _footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#d3ddd6"))
    canvas.line(14 * mm, 12 * mm, document.pagesize[0] - 14 * mm, 12 * mm)
    canvas.setFont("OmskSans", 7)
    canvas.setFillColor(colors.HexColor("#6d7d77"))
    canvas.drawString(14 * mm, 7.5 * mm, "ОмскДоставка 55 · внутренний документ")
    canvas.drawRightString(document.pagesize[0] - 14 * mm, 7.5 * mm, f"Страница {document.page}")
    canvas.restoreState()


def create_route_sheet(driver, orders, tracking_url_for) -> bytes:
    styles = _styles()
    buffer = BytesIO()
    page_size = landscape(A4)
    document = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        leftMargin=13 * mm,
        rightMargin=13 * mm,
        topMargin=12 * mm,
        bottomMargin=17 * mm,
        title="Маршрутный лист — ОмскДоставка 55",
        author="ОмскДоставка 55",
    )
    now_label = " ".join([__import__("datetime").datetime.now().strftime("%d.%m.%Y")])
    story = [
        Paragraph("Маршрутный лист курьера", styles["title"]),
        Paragraph(
            f"Дата: {now_label} · Курьер: {_paragraph(driver.name, styles['body']).getPlainText()} · "
            f"Автомобиль: {_paragraph(driver.vehicle, styles['body']).getPlainText()}",
            styles["subtitle"],
        ),
        Paragraph("Время в пути указано приблизительно и не учитывает текущую дорожную обстановку.", styles["small"]),
        Spacer(1, 4 * mm),
    ]
    rows = [[
        _paragraph("№ / заказ", styles["center"]),
        _paragraph("Получатель / адрес", styles["center"]),
        _paragraph("Окно", styles["center"]),
        _paragraph("Груз", styles["center"]),
        _paragraph("Оплата", styles["center"]),
        _paragraph("QR отслеживания", styles["center"]),
    ]]
    for index, order in enumerate(orders, start=1):
        rows.append(
            [
                _paragraph(f"{index}. {order.order_number}", styles["body"]),
                _paragraph(f"{order.customer.name}<br/>{order.address}<br/>{order.district}", styles["small"]),
                _paragraph(order.time_window, styles["center"]),
                _paragraph(f"{order.cargo_type}<br/>{order.weight_kg:g} кг · {order.volume_m3:g} м³", styles["center"]),
                _paragraph(f"{order.total} ₽", styles["center"]),
                _qr_image(tracking_url_for(order)),
            ]
        )
    table = Table(rows, colWidths=[30 * mm, 82 * mm, 28 * mm, 34 * mm, 24 * mm, 28 * mm], repeatRows=1)
    table.setStyle(_base_table_style())
    story.append(table)
    story.extend([Spacer(1, 8 * mm), Paragraph("Подпись курьера: ____________________   Время возврата: __________", styles["body"])])
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def create_waybill(driver, orders, tracking_url_for) -> bytes:
    styles = _styles()
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=17 * mm,
        rightMargin=17 * mm,
        topMargin=17 * mm,
        bottomMargin=18 * mm,
        title="Транспортная накладная — ОмскДоставка 55",
        author="ОмскДоставка 55",
    )
    total_weight = sum(order.weight_kg for order in orders)
    total_volume = sum(order.volume_m3 for order in orders)
    first_order = orders[0] if orders else None
    story = [
        Paragraph("Транспортная накладная", styles["title"]),
        Paragraph("ОмскДоставка 55 · внутренний документ смены", styles["subtitle"]),
        Table(
            [
                [_paragraph("Дата", styles["body"]), _paragraph(__import__("datetime").datetime.now().strftime("%d.%m.%Y"), styles["body"])],
                [_paragraph("Курьер", styles["body"]), _paragraph(driver.name, styles["body"])],
                [_paragraph("Автомобиль", styles["body"]), _paragraph(driver.vehicle, styles["body"])],
                [_paragraph("Телефон", styles["body"]), _paragraph(driver.phone, styles["body"])],
                [_paragraph("Заказов", styles["body"]), _paragraph(len(orders), styles["body"])],
                [_paragraph("Общий вес / объём", styles["body"]), _paragraph(f"{total_weight:.1f} кг / {total_volume:.2f} м³", styles["body"])],
            ],
            colWidths=[50 * mm, 110 * mm],
            style=_base_table_style(),
        ),
        Spacer(1, 9 * mm),
        Paragraph("Состав маршрута", styles["title"]),
    ]
    rows = [[
        _paragraph("№", styles["center"]),
        _paragraph("Заказ", styles["center"]),
        _paragraph("Адрес", styles["center"]),
        _paragraph("Груз", styles["center"]),
        _paragraph("Сумма", styles["center"]),
    ]]
    for index, order in enumerate(orders, start=1):
        rows.append(
            [
                _paragraph(index, styles["center"]),
                _paragraph(order.order_number, styles["center"]),
                _paragraph(f"{order.address}<br/>{order.district}", styles["small"]),
                _paragraph(f"{order.cargo_type}, {order.weight_kg:g} кг", styles["center"]),
                _paragraph(f"{order.total} ₽", styles["center"]),
            ]
        )
    table = Table(rows, colWidths=[14 * mm, 31 * mm, 80 * mm, 35 * mm, 28 * mm], repeatRows=1)
    table.setStyle(_base_table_style())
    story.append(table)
    if first_order:
        story.extend(
            [
                Spacer(1, 8 * mm),
                Paragraph("Первая остановка — QR-ссылка", styles["body"]),
                _qr_image(tracking_url_for(first_order), 25),
            ]
        )
    story.extend(
        [
            Spacer(1, 12 * mm),
            Paragraph("Груз принял: ____________________   Груз сдал: ____________________", styles["body"]),
        ]
    )
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
