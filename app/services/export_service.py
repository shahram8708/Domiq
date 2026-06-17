"""Export service for generating PDF quotations in DOMIQ."""

import io
from datetime import datetime

import structlog
from flask import current_app
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.exceptions import NotFoundError, ValidationError
from app.extensions import db
from app.repositories.quotation_repository import QuotationRepository
from app.services.storage import get_storage_provider

logger = structlog.get_logger(__name__)

BRAND_NAVY = HexColor("#1B2B4B")
BRAND_GOLD = HexColor("#C9A96E")
BRAND_LIGHT_GREY = HexColor("#F8F6F3")
BRAND_MID_GREY = HexColor("#E5E1DC")
BRAND_TEXT = HexColor("#2C2C2C")
BRAND_MUTED = HexColor("#7A7A7A")

_quotation_repo = QuotationRepository()


class ExportService:
    """Service for generating and managing PDF quotation exports."""

    def generate_pdf(self, quotation_id: str) -> str:
        """Generate a PDF document for a quotation and store it.

        Args:
            quotation_id: The quotation's ID.

        Returns:
            The storage key of the generated PDF.

        Raises:
            NotFoundError: If quotation not found.
            ValidationError: If quotation is not finalised.
        """
        quotation = _quotation_repo.get_by_id_with_full_detail(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")

        if not quotation.is_finalised:
            raise ValidationError("PDF can only be generated for finalised quotations.")

        pdf_key = f"exports/quotation_{quotation_id}_{datetime.utcnow().strftime('%Y%m%d')}.pdf"
        buffer = io.BytesIO()

        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
            leftMargin=2 * cm,
            rightMargin=2 * cm,
        )

        styles = getSampleStyleSheet()
        story = []

        header_data = [
            [
                Paragraph('<font size="22" color="#1B2B4B"><b>DOMIQ</b></font><br/>'
                          '<font size="9" color="#C9A96E">Singapore Renovation Platform</font>', styles["Normal"]),
                Paragraph(
                    f'<font size="12" color="#1B2B4B"><b>QUOTATION #{quotation_id[:8].upper()}</b></font><br/>'
                    f'<font size="9" color="#7A7A7A">Date: {quotation.created_at.strftime("%d %B %Y")}</font>',
                    ParagraphStyle("right", alignment=2),
                ),
            ]
        ]
        header_table = Table(header_data, colWidths=[9 * cm, 9 * cm])
        header_table.setStyle(TableStyle([("ALIGN", (1, 0), (1, 0), "RIGHT")]))
        story.append(header_table)
        story.append(HRFlowable(width="100%", thickness=2, color=BRAND_GOLD))
        story.append(Spacer(1, 0.5 * cm))

        status_color = "#1B2B4B" if quotation.is_finalised else "#C9A96E"
        status_text = "FINALISED" if quotation.is_finalised else "DRAFT — NOT FINAL"
        story.append(Paragraph(f'<font color="{status_color}"><b>✓ {status_text}</b></font>', styles["Normal"]))
        story.append(Spacer(1, 0.3 * cm))

        project = quotation.project
        user = project.user if project else None
        tier = quotation.package_tier

        info_data = [
            [
                Paragraph(
                    f"<b>Prepared For</b><br/>{getattr(user, 'full_name', 'N/A')}<br/>"
                    f"{getattr(user, 'email', '')}<br/>{getattr(user, 'phone', '') or ''}",
                    styles["Normal"],
                ),
                Paragraph(
                    f"<b>Project Details</b><br/>{getattr(project, 'name', 'N/A')}<br/>"
                    f"{getattr(project, 'property_type', '').upper()}<br/>"
                    f"{tier.name if tier else 'N/A'} Package<br/>"
                    f"Start: {project.estimated_start.strftime('%d %B %Y') if project and project.estimated_start else 'TBD'}",
                    styles["Normal"],
                ),
            ]
        ]
        info_table = Table(info_data, colWidths=[9 * cm, 9 * cm])
        story.append(info_table)
        story.append(Spacer(1, 0.5 * cm))

        pkg_data = [[Paragraph(
            f'<font color="white"><b>{tier.name if tier else ""} Package — {project.room_count() if project else 0} Room(s) Renovated</b></font>',
            styles["Normal"],
        )]]
        pkg_table = Table(pkg_data, colWidths=[18 * cm])
        pkg_table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BRAND_NAVY), ("PADDING", (0, 0), (-1, -1), 8)]))
        story.append(pkg_table)
        story.append(Spacer(1, 0.3 * cm))

        rooms_seen = []
        items_by_room = {}
        for item in quotation.items:
            rid = item.room_id or "general"
            if rid not in items_by_room:
                items_by_room[rid] = []
                rooms_seen.append(rid)
            items_by_room[rid].append(item)

        for rid in rooms_seen:
            room_items = items_by_room[rid]
            first_item = room_items[0]
            room_name = first_item.room.name if first_item.room else "General"
            room_type = first_item.room.room_type.replace("_", " ").title() if first_item.room else ""

            story.append(Paragraph(f"<b>{room_name}</b> <font color='#7A7A7A'>({room_type})</font>", styles["Normal"]))

            table_data = [["Description", "Qty", "Unit", "Unit Price (SGD)", "Total (SGD)"]]
            for i, item in enumerate(sorted(room_items, key=lambda x: x.sort_order)):
                unit_price_str = f"{float(item.unit_price):,.2f}"
                if item.has_admin_override:
                    unit_price_str = f"~~{unit_price_str}~~ {float(item.admin_override_price):,.2f}"
                table_data.append([
                    item.description,
                    f"{float(item.quantity):.1f}",
                    item.unit or "lot",
                    unit_price_str,
                    f"{float(item.line_total):,.2f}",
                ])

            room_total = sum(float(it.line_total) for it in room_items)
            table_data.append(["", "", "", "Room Subtotal:", f"SGD {room_total:,.2f}"])

            t = Table(table_data, colWidths=[7 * cm, 2 * cm, 2 * cm, 3.5 * cm, 3.5 * cm])
            ts = TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT_GREY),
                ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_NAVY),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, BRAND_LIGHT_GREY]),
                ("FONTNAME", (3, -1), (-1, -1), "Helvetica-Bold"),
                ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, BRAND_MID_GREY),
            ])
            t.setStyle(ts)
            story.append(t)
            story.append(Spacer(1, 0.2 * cm))

        story.append(HRFlowable(width="100%", thickness=1, color=BRAND_GOLD))
        story.append(Spacer(1, 0.3 * cm))

        summary_data = [
            ["Materials & Base Work", f"SGD {float(quotation.subtotal):,.2f}"],
            ["Labour", f"SGD {float(quotation.labour_total):,.2f}"],
            ["Installation", f"SGD {float(quotation.installation_total):,.2f}"],
            ["Add-On Services", f"SGD {float(quotation.addons_total):,.2f}"],
        ]
        if quotation.discount_amount and float(quotation.discount_amount) > 0:
            summary_data.append([
                f"Discount ({quotation.discount_reason or 'Applied'})",
                f"- SGD {float(quotation.discount_amount):,.2f}",
            ])
        summary_data.append(["TOTAL PAYABLE (SGD)", f"SGD {float(quotation.grand_total):,.2f}"])

        st = Table(summary_data, colWidths=[9 * cm, 4 * cm], hAlign="RIGHT")
        st_style = TableStyle([
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, -1), (-1, -1), 14),
            ("BACKGROUND", (0, -1), (-1, -1), BRAND_NAVY),
            ("TEXTCOLOR", (0, -1), (-1, -1), colors.white),
            ("TOPPADDING", (0, -1), (-1, -1), 8),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, BRAND_MID_GREY),
        ])
        st.setStyle(st_style)
        story.append(st)
        story.append(Spacer(1, 0.5 * cm))

        story.append(Paragraph("<b>Terms & Conditions</b>", ParagraphStyle("h3", fontSize=10, textColor=BRAND_NAVY)))
        terms = [
            "This quotation is valid for 30 days from the date of issue.",
            "Prices are in Singapore Dollars (SGD) and inclusive of GST where applicable.",
            "A 30% deposit is required upon acceptance of this quotation.",
            "Final pricing may vary based on on-site assessment and material availability.",
            "DOMIQ is a technology platform. Renovation works are carried out by licensed contractors.",
        ]
        for term in terms:
            story.append(Paragraph(f"• {term}", ParagraphStyle("term", fontSize=8, textColor=BRAND_MUTED, leftIndent=10)))

        doc.build(story)
        pdf_bytes = buffer.getvalue()

        provider = get_storage_provider()
        provider.upload_bytes(pdf_key, pdf_bytes, "application/pdf")

        try:
            _quotation_repo.set_pdf_key(quotation, pdf_key)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        logger.info(
            "Quotation PDF generated",
            quotation_id=quotation_id,
            pdf_key=pdf_key,
            file_size_bytes=len(pdf_bytes),
        )
        return pdf_key

    def get_export_url(self, quotation_id: str) -> str:
        """Get a signed read URL for an existing PDF export.

        Args:
            quotation_id: The quotation's ID.

        Returns:
            The signed URL string.

        Raises:
            NotFoundError: If quotation not found.
            ValidationError: If PDF has not been generated.
        """
        quotation = _quotation_repo.get_by_id(quotation_id)
        if not quotation:
            raise NotFoundError("Quotation not found.")
        if not quotation.pdf_key:
            raise ValidationError("PDF not yet generated for this quotation.")

        provider = get_storage_provider()
        ttl = int(current_app.config.get("EXPORT_URL_EXPIRY_SECONDS", 900))
        return provider.get_signed_read_url(quotation.pdf_key, ttl)
