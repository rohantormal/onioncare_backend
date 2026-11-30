"""ReportLab PDF builder with Unicode Marathi/English font registration and safe layout."""

from io import BytesIO
import logging
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import get_settings


logger = logging.getLogger("onioncare.pdf")
settings = get_settings()

_UNICODE_FONT_NAME = "OnionCareUnicode"
_UNICODE_FONT_BOLD = "OnionCareUnicodeBold"


def _resolve_unicode_font_paths() -> tuple[Path | None, Path | None]:
    """Locate a Unicode TTF font supporting English and Devanagari/Marathi glyphs."""
    candidates: list[tuple[Path, Path | None]] = []
    if settings.PDF_FONT_PATH:
        configured = Path(settings.PDF_FONT_PATH)
        candidates.append((configured, None))

    # Windows system fonts (Nirmala UI supports Latin + Devanagari)
    candidates.append(
        (Path(r"C:\Windows\Fonts\Nirmala.ttf"), Path(r"C:\Windows\Fonts\NirmalaB.ttf"))
    )
    candidates.append(
        (Path(r"C:\Windows\Fonts\mangal.ttf"), Path(r"C:\Windows\Fonts\mangalb.ttf"))
    )
    # Linux / Render common Noto Devanagari paths
    candidates.append(
        (
            Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"),
        )
    )

    for regular_path, bold_path in candidates:
        if regular_path.is_file():
            resolved_bold = bold_path if (bold_path and bold_path.is_file()) else regular_path
            return regular_path, resolved_bold
    return None, None


def get_pdf_fonts() -> tuple[str, str]:
    """Register and return `(regular_font_name, bold_font_name)` for ReportLab."""
    registered = set(pdfmetrics.getRegisteredFontNames())
    if _UNICODE_FONT_NAME in registered:
        bold_name = (
            _UNICODE_FONT_BOLD
            if _UNICODE_FONT_BOLD in registered
            else _UNICODE_FONT_NAME
        )
        return _UNICODE_FONT_NAME, bold_name

    regular_path, bold_path = _resolve_unicode_font_paths()
    if regular_path is not None:
        try:
            pdfmetrics.registerFont(TTFont(_UNICODE_FONT_NAME, str(regular_path)))
            if bold_path is not None and bold_path != regular_path:
                pdfmetrics.registerFont(TTFont(_UNICODE_FONT_BOLD, str(bold_path)))
                return _UNICODE_FONT_NAME, _UNICODE_FONT_BOLD
            return _UNICODE_FONT_NAME, _UNICODE_FONT_NAME
        except Exception as exc:
            logger.warning("Failed to register Unicode TTF font: %s", exc.__class__.__name__)

    return "Helvetica", "Helvetica-Bold"


def _safe_para(text: Any, style: ParagraphStyle) -> Paragraph:
    """Escape XML entities and wrap text cleanly inside a ReportLab Paragraph."""
    raw = "Unavailable" if text is None or str(text).strip() == "" else str(text)
    escaped = escape(raw).replace("\n", "<br/>")
    return Paragraph(escaped, style)


def _build_styles() -> dict[str, ParagraphStyle]:
    """Build consistent ReportLab ParagraphStyles using the active Unicode font."""
    regular_font, bold_font = get_pdf_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "OnionTitle",
            parent=base["Heading1"],
            fontName=bold_font,
            fontSize=18,
            leading=22,
            textColor=colors.HexColor("#1B5E20"),
            spaceAfter=6,
        ),
        "subtitle": ParagraphStyle(
            "OnionSubtitle",
            parent=base["Normal"],
            fontName=regular_font,
            fontSize=9.5,
            leading=13,
            textColor=colors.HexColor("#4E5D52"),
            spaceAfter=10,
        ),
        "heading": ParagraphStyle(
            "OnionSection",
            parent=base["Heading2"],
            fontName=bold_font,
            fontSize=12.5,
            leading=16,
            textColor=colors.HexColor("#2E7D32"),
            spaceBefore=10,
            spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "OnionBody",
            parent=base["Normal"],
            fontName=regular_font,
            fontSize=9.5,
            leading=13.5,
            textColor=colors.HexColor("#1F2933"),
            spaceAfter=4,
        ),
        "body_bold": ParagraphStyle(
            "OnionBodyBold",
            parent=base["Normal"],
            fontName=bold_font,
            fontSize=9.5,
            leading=13.5,
            textColor=colors.HexColor("#1F2933"),
        ),
        "notice": ParagraphStyle(
            "OnionNotice",
            parent=base["Normal"],
            fontName=regular_font,
            fontSize=9,
            leading=12.5,
            textColor=colors.HexColor("#7F4F00"),
            backColor=colors.HexColor("#FFF8E1"),
            borderPadding=6,
            spaceAfter=6,
        ),
    }


def _kv_table(rows: list[tuple[str, Any]], styles: dict[str, ParagraphStyle]) -> Table:
    """Create a styled two-column key/value table with automatic wrapping."""
    table_data = [
        [_safe_para(label, styles["body_bold"]), _safe_para(value, styles["body"])]
        for label, value in rows
    ]
    table = Table(table_data, colWidths=[52 * mm, 120 * mm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F8E9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CFD8DC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _resolve_safe_local_image(image_path: str | None) -> Path | None:
    """Resolve an image path strictly within `upload_dir_path` if present on disk."""
    if not image_path:
        return None
    upload_root = settings.upload_dir_path.resolve()
    candidate = Path(image_path)
    if not candidate.is_absolute():
        candidate = (settings.upload_dir_path.parent / candidate).resolve()
    else:
        candidate = candidate.resolve()

    if not candidate.is_relative_to(upload_root):
        return None
    if not candidate.is_file():
        return None
    return candidate


def render_scan_report_pdf(report_data: dict[str, Any]) -> bytes:
    """Render an individual scan diagnostic and verified guidance report as PDF bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="OnionCare AI Scan Diagnostic Report",
    )
    styles = _build_styles()
    story: list[Any] = []

    story.append(_safe_para("OnionCare AI — Onion Leaf Diagnostic Report", styles["title"]))
    story.append(
        _safe_para(
            f"Report ID: {report_data['report_id']}  |  Generated: {report_data['generated_at']}",
            styles["subtitle"],
        )
    )

    story.append(_safe_para("1. Farmer & Farm Information", styles["heading"]))
    farm_info = report_data.get("farm") or {}
    story.append(
        _kv_table(
            [
                ("Farmer Name", report_data["user_name"]),
                ("Preferred Language", report_data["preferred_language"]),
                ("Farm Name", farm_info.get("farm_name") or "Not assigned"),
                ("Farm Location", farm_info.get("location") or "Unavailable"),
                ("Soil Type", farm_info.get("soil_type") or "Unavailable"),
            ],
            styles,
        )
    )
    story.append(Spacer(1, 6))

    story.append(_safe_para("2. Scan & AI Prediction Details", styles["heading"]))
    story.append(
        _kv_table(
            [
                ("Scan ID", report_data["scan_id"]),
                ("Scan Date", report_data["scan_date"]),
                ("Scan Status", report_data["scan_status"]),
                ("Predicted Classification", report_data["predicted_disease"]),
                ("Confidence Score", report_data["confidence_display"]),
                ("Prediction Status", report_data["prediction_status"]),
            ],
            styles,
        )
    )

    if report_data.get("uncertainty_notice"):
        story.append(Spacer(1, 6))
        story.append(_safe_para(report_data["uncertainty_notice"], styles["notice"]))

    safe_img = _resolve_safe_local_image(report_data.get("image_path"))
    if safe_img is not None:
        try:
            story.append(Spacer(1, 6))
            story.append(_safe_para("Submitted Leaf Image", styles["body_bold"]))
            story.append(Spacer(1, 3))
            story.append(RLImage(str(safe_img), width=75 * mm, height=55 * mm, kind="proportional"))
        except Exception:
            story.append(_safe_para("Submitted Leaf Image: Unavailable for rendering", styles["body"]))
    else:
        story.append(Spacer(1, 4))
        story.append(_safe_para("Submitted Leaf Image: Not stored locally or unavailable", styles["body"]))

    story.append(_safe_para("3. Disease Symptoms", styles["heading"]))
    story.append(_safe_para(report_data.get("symptoms") or "Unavailable", styles["body"]))

    story.append(_safe_para("4. Verified Treatment Information", styles["heading"]))
    treatments = report_data.get("treatments") or []
    if not treatments:
        story.append(
            _safe_para(
                report_data.get("treatment_unavailable_note")
                or "No verified treatment information available.",
                styles["body"],
            )
        )
    else:
        for tr in treatments:
            story.append(
                _kv_table(
                    [
                        ("Overview", tr.get("treatment_overview")),
                        ("Cultural Management", tr.get("cultural_management") or "Unavailable"),
                        ("Sanitation", tr.get("sanitation_practices") or "Unavailable"),
                        ("Organic Options", tr.get("organic_management_options") or "Unavailable"),
                        ("Verified Chemical Info", tr.get("chemical_treatment_info") or "Not applicable"),
                        ("Source Reference", tr.get("source_reference")),
                    ],
                    styles,
                )
            )
            story.append(Spacer(1, 5))

    story.append(_safe_para("5. Verified Spray Recommendations", styles["heading"]))
    sprays = report_data.get("sprays") or []
    if not sprays:
        story.append(
            _safe_para(
                report_data.get("spray_unavailable_note")
                or "No verified spray recommendation available. Never apply unverified dosages.",
                styles["body"],
            )
        )
    else:
        for sp in sprays:
            story.append(
                _kv_table(
                    [
                        ("Product Name", sp.get("product_name")),
                        ("Active Ingredient", sp.get("active_ingredient")),
                        ("Dosage", f"{sp.get('dosage')} {sp.get('dosage_unit')}"),
                        ("Application Method", sp.get("application_method")),
                        ("Precautions", sp.get("precautions") or "Follow approved label PPE rules"),
                        ("Source Reference", sp.get("source_reference")),
                    ],
                    styles,
                )
            )
            story.append(Spacer(1, 5))

    story.append(_safe_para("6. Preventive Tips & Sources", styles["heading"]))
    tips = report_data.get("tips") or []
    if not tips:
        story.append(_safe_para("No preventive crop tips recorded yet.", styles["body"]))
    else:
        for tip in tips:
            story.append(
                _safe_para(
                    f"• [{tip['language']} / {tip['category']}] {tip['title']}: {tip['description']}",
                    styles["body"],
                )
            )

    sources = report_data.get("source_references") or []
    story.append(Spacer(1, 6))
    story.append(
        _safe_para(
            "Agricultural Sources: " + (", ".join(sources) if sources else "None verified"),
            styles["subtitle"],
        )
    )

    doc.build(story)
    return buffer.getvalue()


def render_user_summary_pdf(summary_data: dict[str, Any]) -> bytes:
    """Render a complete farmer analytics and recommendation summary PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="OnionCare AI User Summary Report",
    )
    styles = _build_styles()
    story: list[Any] = []

    story.append(_safe_para("OnionCare AI — Farmer Analytics Summary Report", styles["title"]))
    story.append(
        _safe_para(
            f"Farmer: {summary_data['user_name']}  |  Generated: {summary_data['generated_at']}",
            styles["subtitle"],
        )
    )

    story.append(_safe_para("1. Overall Scan & Health Distribution", styles["heading"]))
    hd = summary_data["health_distribution"]
    story.append(
        _kv_table(
            [
                ("Total Scans", summary_data["total_scans"]),
                ("Total Farms", summary_data["total_farms"]),
                ("Healthy Scans", f"{hd['healthy_count']} ({hd['healthy_percentage']}%)"),
                ("Diseased Scans", f"{hd['diseased_count']} ({hd['diseased_percentage']}%)"),
                ("Uncertain Scans", f"{hd['uncertain_count']} ({hd['uncertain_percentage']}%)"),
            ],
            styles,
        )
    )

    story.append(_safe_para("2. Farm-wise Statistics", styles["heading"]))
    farms = summary_data.get("farm_stats") or []
    if not farms:
        story.append(_safe_para("No farms registered for the selected filters.", styles["body"]))
    else:
        rows = [
            [_safe_para(h, styles["body_bold"]) for h in ("Farm Name", "Area", "Total Scans", "Healthy", "Diseased")]
        ]
        for f in farms:
            rows.append(
                [
                    _safe_para(f["farm_name"], styles["body"]),
                    _safe_para(f"{f['area']} {f['area_unit']}" if f["area"] else "N/A", styles["body"]),
                    _safe_para(f["total_scans"], styles["body"]),
                    _safe_para(f["healthy_scans"], styles["body"]),
                    _safe_para(f["disease_detected_scans"], styles["body"]),
                ]
            )
        t = Table(rows, colWidths=[56 * mm, 32 * mm, 28 * mm, 28 * mm, 28 * mm], hAlign="LEFT")
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8F5E9")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CFD8DC")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(t)

    story.append(_safe_para("3. Disease Distribution", styles["heading"]))
    diseases = summary_data.get("disease_distribution") or []
    if not diseases:
        story.append(_safe_para("No confirmed disease detections recorded.", styles["body"]))
    else:
        for d in diseases:
            story.append(
                _safe_para(
                    f"• {d['disease_name']}: {d['total_detections']} detections "
                    f"({d['percentage_of_valid_predictions']}%)",
                    styles["body"],
                )
            )

    story.append(_safe_para("4. Monthly Scan Statistics", styles["heading"]))
    monthly = summary_data.get("monthly_stats") or []
    if not monthly:
        story.append(_safe_para("No monthly scan records available.", styles["body"]))
    else:
        for m in monthly:
            story.append(
                _safe_para(
                    f"• {m['month']}: Total={m['total_scans']}, Healthy={m['healthy_scans']}, "
                    f"Diseased={m['diseased_scans']}, Uncertain={m['uncertain_scans']}",
                    styles["body"],
                )
            )

    story.append(_safe_para("5. Recommendation History Summary", styles["heading"]))
    rec_summary = summary_data.get("recommendation_summary") or []
    if not rec_summary:
        story.append(_safe_para("No recommendation history recorded yet.", styles["body"]))
    else:
        for r in rec_summary:
            story.append(
                _safe_para(
                    f"• {r['created_at']} | Disease: {r['disease_name'] or 'Uncertain'} | "
                    f"Status: {r['recommendation_status']}",
                    styles["body"],
                )
            )

    doc.build(story)
    return buffer.getvalue()
