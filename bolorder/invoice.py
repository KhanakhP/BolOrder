"""Invoice PDF with ReportLab. Prices include GST; the GST share is shown per line."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DISTRIBUTOR = "Mehta Distributors (fictional), Surat"


def write_invoice(order, lines, retailer, products: dict, out_dir: str = "invoices") -> str:
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    path = str(Path(out_dir) / f"invoice_{order.order_id}.pdf")
    styles = getSampleStyleSheet()
    rows = [["Product", "Units", "Free", "Rate (Rs)", "Disc %", "GST %", "Amount (Rs)"]]
    gst_total = 0.0
    for ln in lines:
        p = products[ln.sku]
        gst_total += ln.line_total - ln.line_total / (1 + p.gst_pct / 100)
        rows.append([Paragraph(p.name, styles["BodyText"]), ln.units, ln.free_units,
                     f"{ln.unit_rate:.2f}", f"{ln.discount_pct:g}", f"{p.gst_pct:g}",
                     f"{ln.line_total:.2f}"])
    rows.append(["Total", "", "", "", "", "", f"{order.total:.2f}"])
    table = Table(rows, colWidths=[190, 45, 40, 60, 45, 45, 75], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story = [
        Paragraph(f"<b>Tax invoice</b> &nbsp; {order.order_id}", styles["Title"]),
        Paragraph(DISTRIBUTOR, styles["Normal"]),
        Paragraph(f"Bill to: {retailer.shop_name}, {retailer.area} ({retailer.retailer_id})",
                  styles["Normal"]),
        Paragraph(f"Date: {order.created_at[:10]}", styles["Normal"]),
        Spacer(1, 12), table, Spacer(1, 8),
        Paragraph(f"Prices include GST. GST included: Rs {gst_total:.2f}. "
                  "Free units come from active schemes.", styles["Italic"]),
    ]
    SimpleDocTemplate(path, pagesize=A4, title=f"Invoice {order.order_id}").build(story)
    return path
