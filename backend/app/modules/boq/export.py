"""Separate-cover Financial Bid exports (Excel BOQ workbook + A4 Quotation PDF)."""

from html import escape
from io import BytesIO

import pymupdf

from app.domain.models import OrganizationRecord, TenderRecord
from app.modules.boq.schemas import QuotationOut


def render_boq_xlsx(
    *,
    quotation: QuotationOut,
    tender: TenderRecord,
    org: OrganizationRecord,
) -> bytes:
    """Export an editable Excel financial bid workbook strictly separated from technical bid."""
    import openpyxl  # type: ignore[import-untyped]
    from openpyxl.styles import Font, PatternFill  # type: ignore[import-untyped]

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    # Sheet 1: Financial Bid Summary
    ws_sum = wb.active
    ws_sum.title = "Financial Bid Summary"
    ws_sum.append(["FINANCIAL BID SUMMARY (SEPARATE COVER)"])
    ws_sum["A1"].font = Font(size=14, bold=True, color="0F172A")
    ws_sum.append(["Organization", org.name])
    ws_sum.append(["Tender Title", tender.title])
    ws_sum.append(["Reference Number", tender.reference_number])
    ws_sum.append(["Quotation Title", quotation.title])
    ws_sum.append(["Version", f"v{quotation.current_version}"])
    ws_sum.append(["Status", quotation.status.upper()])
    ws_sum.append(["Currency", quotation.currency])
    ws_sum.append(["Tax Basis", "Tax-Inclusive" if quotation.is_tax_inclusive else "Tax-Exclusive"])
    ws_sum.append(
        [
            "Submission Cover",
            "Separate Financial Cover Required"
            if quotation.separate_cover_required
            else "Combined Cover",
        ]
    )
    ws_sum.append([])
    ws_sum.append(["Metric", f"Amount ({quotation.currency})"])
    ws_sum.append(["Subtotal", float(quotation.subtotal_amount)])
    ws_sum.append(["Discounts", float(quotation.discount_total)])
    ws_sum.append(["Additional Charges", float(quotation.additional_charges_total)])
    ws_sum.append(["Taxable Amount", float(quotation.taxable_amount)])
    ws_sum.append(["Taxes (Configured)", float(quotation.tax_total)])
    ws_sum.append(["Rounding Adjustment", float(quotation.rounding_adjustment)])
    ws_sum.append(["GRAND TOTAL", float(quotation.grand_total)])
    ws_sum.cell(row=ws_sum.max_row, column=1).font = Font(bold=True)
    ws_sum.cell(row=ws_sum.max_row, column=2).font = Font(bold=True)
    ws_sum.column_dimensions["A"].width = 30
    ws_sum.column_dimensions["B"].width = 48

    # Sheet 2: BOQ Pricing Schedule
    ws_boq = wb.create_sheet("BOQ Schedule")
    headers = [
        "Item No",
        "Section",
        "Description",
        "Quantity",
        "Unit",
        "Material",
        "Labour",
        "Equipment",
        "Other Direct",
        "Overhead %",
        "Profit %",
        f"Quoted Rate ({quotation.currency})",
        "Tax %",
        f"Amount ({quotation.currency})",
        f"Tax Amount ({quotation.currency})",
        "Remarks",
    ]
    ws_boq.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws_boq.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for idx, item in enumerate(quotation.items, start=2):
        ws_boq.append(
            [
                item.item_number or "",
                item.section_name or "",
                item.description,
                float(item.quantity) if item.quantity is not None else None,
                item.unit or "",
                float(item.material_cost),
                float(item.labour_cost),
                float(item.equipment_cost),
                float(item.other_direct_cost),
                float(item.overhead_percent),
                float(item.profit_margin_percent),
                float(item.quoted_rate) if item.quoted_rate is not None else None,
                float(item.tax_rate_percent) if item.tax_rate_percent is not None else None,
                f"=IF(OR(D{idx}=\"\",L{idx}=\"\"),0,ROUND(D{idx}*L{idx},2))",
                float(item.tax_amount),
                item.remarks or "",
            ]
        )
    ws_boq.column_dimensions["C"].width = 46

    # Sheet 3: Adjustments
    if quotation.adjustments:
        ws_adj = wb.create_sheet("Adjustments")
        ws_adj.append(["Type", "Label", "Mode", "Value", f"Computed Amount ({quotation.currency})"])
        for adj in quotation.adjustments:
            ws_adj.append(
                [adj.adjustment_type, adj.label, adj.calc_mode, float(adj.value), float(adj.computed_amount)]
            )

    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def render_quotation_pdf(
    *,
    quotation: QuotationOut,
    tender: TenderRecord,
    org: OrganizationRecord,
) -> bytes:
    """Export an A4 Financial Bid PDF strictly separate from the technical bid dossier."""
    item_rows = "".join(
        "<tr>"
        f"<td>{escape(item.item_number or '-')}</td>"
        f"<td>{escape(item.description)}</td>"
        f"<td style='text-align:right'>{escape(str(item.quantity) if item.quantity is not None else '-')}</td>"
        f"<td>{escape(item.unit or '-')}</td>"
        f"<td style='text-align:right'>{escape(f'{item.quoted_rate:.2f}' if item.quoted_rate is not None else '-')}</td>"
        f"<td style='text-align:right'>{escape(f'{item.item_amount:.2f}')}</td>"
        "</tr>"
        for item in quotation.items
    )
    adj_rows = "".join(
        "<tr>"
        f"<td>{escape(adj.adjustment_type.title())}: {escape(adj.label)}</td>"
        f"<td style='text-align:right'>{escape(f'{adj.value} ({adj.calc_mode})')}</td>"
        f"<td style='text-align:right'>{escape(f'{adj.computed_amount:.2f}')}</td>"
        "</tr>"
        for adj in quotation.adjustments
    )
    cover_note = (
        "<strong>SEPARATE COVER NOTICE:</strong> Submit this Financial Bid separately from "
        "the Technical/Compliance Bid dossier."
        if quotation.separate_cover_required
        else ""
    )
    html = f"""
    <html>
    <head>
      <style>
        body {{ font-family: Helvetica, Arial, sans-serif; font-size: 9.5pt; color: #0f172a; }}
        h1 {{ font-size: 15pt; color: #0f172a; margin-bottom: 4pt; }}
        h2 {{ font-size: 11pt; color: #1d4ed8; border-bottom: 1px solid #cbd5e1; margin-top: 12pt; }}
        .meta {{ font-size: 8.5pt; color: #475569; margin-bottom: 10pt; }}
        .notice {{ background: #eff6ff; border: 1px solid #bfdbfe; padding: 6pt 8pt; font-size: 8.5pt; margin-bottom: 10pt; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 6pt; font-size: 8.5pt; }}
        th, td {{ border: 1px solid #cbd5e1; padding: 4pt 6pt; text-align: left; }}
        th {{ background-color: #f1f5f9; }}
      </style>
    </head>
    <body>
      <h1>Financial Bid Quotation — {escape(org.name)}</h1>
      <div class="meta">
        Tender: <strong>{escape(tender.title)}</strong> (Ref: {escape(tender.reference_number)})<br/>
        Quotation: {escape(quotation.title)} | Version: v{quotation.current_version} |
        Status: {escape(quotation.status.upper())} | Currency: {escape(quotation.currency)}
      </div>
      {f'<div class="notice">{cover_note}</div>' if cover_note else ''}
      <h2>1. Priced BOQ Schedule</h2>
      <table>
        <tr>
          <th>Item</th><th>Description</th><th>Qty</th><th>Unit</th>
          <th>Quoted Rate</th><th>Amount</th>
        </tr>
        {item_rows or '<tr><td colspan="6">No BOQ items priced yet.</td></tr>'}
      </table>
      {f'<h2>2. Configured Adjustments</h2><table><tr><th>Label</th><th>Rule</th><th>Amount</th></tr>{adj_rows}</table>' if adj_rows else ''}
      <h2>Summary ({escape(quotation.currency)})</h2>
      <table>
        <tr><th>Subtotal</th><td style="text-align:right">{quotation.subtotal_amount:.2f}</td></tr>
        <tr><th>Discounts</th><td style="text-align:right">{quotation.discount_total:.2f}</td></tr>
        <tr><th>Additional Charges</th><td style="text-align:right">{quotation.additional_charges_total:.2f}</td></tr>
        <tr><th>Taxable Amount</th><td style="text-align:right">{quotation.taxable_amount:.2f}</td></tr>
        <tr><th>Taxes (Configured)</th><td style="text-align:right">{quotation.tax_total:.2f}</td></tr>
        <tr><th>Rounding Adjustment</th><td style="text-align:right">{quotation.rounding_adjustment:.2f}</td></tr>
        <tr><th><strong>GRAND TOTAL</strong></th><td style="text-align:right"><strong>{quotation.grand_total:.2f}</strong></td></tr>
      </table>
    </body>
    </html>
    """
    story: Any = pymupdf.Story(html=html)  # type: ignore[no-untyped-call]
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    buf = BytesIO()
    writer: Any = pymupdf.DocumentWriter(buf)  # type: ignore[no-untyped-call]
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()
    return buf.getvalue()
