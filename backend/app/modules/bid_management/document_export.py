from html import escape
from io import BytesIO
from typing import Any

import pymupdf
from docx import Document as DocxDocument

from app.domain.models import BidPacketRecord, OrganizationRecord, TenderRecord


def render_bid_packet_docx(
    packet: BidPacketRecord, tender: TenderRecord, org: OrganizationRecord
) -> bytes:
    """Export the structured Bid Packet as an editable Word (.docx) document."""
    doc = DocxDocument()
    sections = packet.generated_sections
    profile: dict[str, Any] = dict(sections.get("company_capability_profile") or {})

    doc.add_heading(f"Bid Submission Dossier — {org.name}", level=0)
    doc.add_paragraph(
        f"Tender: {tender.title} (Ref: {tender.reference_number}) | "
        f"Authority: {tender.issuing_authority or 'N/A'} | "
        f"Tier: {packet.organization_tier.upper()} | Readiness: {packet.completeness_score}%"
    )

    doc.add_heading("1. Company Capability Resume & Credentials", level=1)
    cred_table = doc.add_table(rows=0, cols=2)
    cred_table.style = "Table Grid"
    for key, val in profile.items():
        row = cred_table.add_row().cells
        row[0].text = key.replace("_", " ").title()
        row[1].text = str(val)

    doc.add_heading("2. Required Tender Document Checklist", level=1)
    chk_table = doc.add_table(rows=1, cols=4)
    chk_table.style = "Table Grid"
    hdr = chk_table.rows[0].cells
    hdr[0].text = "Document"
    hdr[1].text = "Status"
    hdr[2].text = "Page Ref"
    hdr[3].text = "Guidance / Evidence"
    for item in packet.required_documents:
        row = chk_table.add_row().cells
        row[0].text = str(item.get("doc_name", ""))
        row[1].text = str(item.get("status", "")).upper()
        page_ref = item.get("citation_page")
        row[2].text = f"Page {page_ref}" if page_ref else "Policy Default"
        row[3].text = str(item.get("evidence_snippet") or item.get("action_hint") or "")

    doc.add_heading("3. Bid Submission Cover Letter", level=1)
    doc.add_paragraph(str(sections.get("cover_letter", "")))

    doc.add_heading("4. EMD / MSME Exemption Declaration", level=1)
    doc.add_paragraph(str(sections.get("emd_or_exemption_declaration", "")))

    projects: list[dict[str, Any]] = list(sections.get("past_projects_schedule") or [])
    doc.add_heading("5. Past Work Orders & Experience Schedule", level=1)
    if projects:
        proj_table = doc.add_table(rows=1, cols=4)
        proj_table.style = "Table Grid"
        phdr = proj_table.rows[0].cells
        phdr[0].text = "Project Title"
        phdr[1].text = "Client"
        phdr[2].text = "Value (INR)"
        phdr[3].text = "Year"
        for proj in projects:
            row = proj_table.add_row().cells
            row[0].text = str(proj.get("title", ""))
            row[1].text = str(proj.get("client", ""))
            val = proj.get("value_inr")
            row[2].text = f"{int(val):,}" if isinstance(val, int) else "-"
            row[3].text = str(proj.get("year") or "-")
    else:
        doc.add_paragraph("No past work orders recorded yet in Company Vault.")

    doc.add_heading("6. Non-Blacklisting & Compliance Undertaking", level=1)
    doc.add_paragraph(str(sections.get("non_blacklisting_undertaking", "")))

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _format_checklist_html(required_documents: list[dict[str, Any]]) -> str:
    rows: list[str] = []
    for item in required_documents:
        page_val = item.get("citation_page")
        page_label = f"Page {page_val}" if page_val else "Default"
        rows.append(
            "<tr>"
            f"<td>{escape(str(item.get('doc_name', '')))}</td>"
            f"<td><strong>{escape(str(item.get('status', '')).upper())}</strong></td>"
            f"<td>{escape(page_label)}</td>"
            f"<td>{escape(str(item.get('action_hint', '')))}</td>"
            "</tr>"
        )
    return "".join(rows)


def _format_projects_html(projects: list[dict[str, Any]]) -> str:
    if not projects:
        return "<p>No past work orders recorded yet in Company Vault.</p>"
    rows: list[str] = []
    for proj in projects:
        val = proj.get("value_inr")
        val_str = f"{int(val):,}" if isinstance(val, int) else "-"
        rows.append(
            "<tr>"
            f"<td>{escape(str(proj.get('title', '')))}</td>"
            f"<td>{escape(str(proj.get('client', '')))}</td>"
            f"<td>{escape(val_str)}</td>"
            f"<td>{escape(str(proj.get('year') or '-'))}</td>"
            "</tr>"
        )
    return (
        "<table><tr><th>Project</th><th>Client</th><th>Value (INR)</th><th>Year</th></tr>"
        + "".join(rows)
        + "</table>"
    )


def _build_pdf_html(
    packet: BidPacketRecord, tender: TenderRecord, org: OrganizationRecord
) -> str:
    sections = packet.generated_sections
    profile: dict[str, Any] = dict(sections.get("company_capability_profile") or {})

    profile_rows = "".join(
        f"<tr><th>{escape(k.replace('_', ' ').title())}</th><td>{escape(str(v))}</td></tr>"
        for k, v in profile.items()
    )
    checklist_rows = _format_checklist_html(packet.required_documents)
    projects: list[dict[str, Any]] = list(sections.get("past_projects_schedule") or [])
    proj_html = _format_projects_html(projects)

    cover_lines = str(sections.get("cover_letter", "")).splitlines()
    cover_html = "<br/>".join(escape(line) for line in cover_lines)
    emd_lines = str(sections.get("emd_or_exemption_declaration", "")).splitlines()
    emd_html = "<br/>".join(escape(line) for line in emd_lines)
    undertaking_lines = str(sections.get("non_blacklisting_undertaking", "")).splitlines()
    undertaking_html = "<br/>".join(escape(line) for line in undertaking_lines)

    return f"""
    <html>
    <head>
      <style>
        body {{ font-family: Helvetica, Arial, sans-serif; font-size: 10pt; color: #1a1a1a; }}
        h1 {{ font-size: 16pt; color: #0b3b60; margin-bottom: 4pt; }}
        h2 {{
          font-size: 12pt; color: #0b3b60; border-bottom: 1px solid #cbd5e1; margin-top: 12pt;
        }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 6pt; font-size: 9pt; }}
        th, td {{ border: 1px solid #cbd5e1; padding: 4pt 6pt; text-align: left; }}
        th {{ background-color: #f1f5f9; }}
        .meta {{ font-size: 9pt; color: #475569; margin-bottom: 10pt; }}
      </style>
    </head>
    <body>
      <h1>Bid Submission Dossier — {escape(org.name)}</h1>
      <div class="meta">
        Tender: <strong>{escape(tender.title)}</strong>
        (Ref: {escape(tender.reference_number)})<br/>
        Track: {escape(packet.organization_tier.upper())}
        | Readiness: {packet.completeness_score}%
      </div>
      <h2>1. Company Capability Resume &amp; Credentials</h2>
      <table>{profile_rows}</table>
      <h2>2. Required Tender Document Checklist</h2>
      <table>
        <tr><th>Document</th><th>Status</th><th>Page</th><th>Guidance</th></tr>
        {checklist_rows}
      </table>
      <h2>3. Bid Submission Cover Letter</h2>
      <p>{cover_html}</p>
      <h2>4. EMD / MSME Exemption Declaration</h2>
      <p>{emd_html}</p>
      <h2>5. Past Work Orders &amp; Experience</h2>
      {proj_html}
      <h2>6. Non-Blacklisting &amp; Compliance Undertaking</h2>
      <p>{undertaking_html}</p>
    </body>
    </html>
    """


def render_bid_packet_pdf(
    packet: BidPacketRecord, tender: TenderRecord, org: OrganizationRecord
) -> bytes:
    """Export the structured Bid Packet as a paginated A4 PDF using PyMuPDF Story."""
    html = _build_pdf_html(packet, tender, org)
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
