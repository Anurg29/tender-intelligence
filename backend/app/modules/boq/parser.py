"""Multi-sheet Excel (XLSX/XLS) and PDF BOQ table extraction with strict validation."""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

_KNOWN_UNITS = {
    "nos",
    "no",
    "number",
    "numbers",
    "unit",
    "units",
    "each",
    "ea",
    "set",
    "sets",
    "pair",
    "pairs",
    "lot",
    "ls",
    "lump sum",
    "job",
    "sqm",
    "sq.m",
    "m2",
    "sqft",
    "sq.ft",
    "cum",
    "cu.m",
    "m3",
    "rm",
    "rmt",
    "mtr",
    "m",
    "km",
    "kg",
    "mt",
    "ton",
    "tonne",
    "gm",
    "g",
    "ltr",
    "litre",
    "l",
    "day",
    "days",
    "month",
    "months",
    "year",
    "years",
    "hr",
    "hrs",
    "hour",
    "hours",
    "box",
    "bag",
    "bags",
    "pkt",
    "roll",
    "point",
    "pts",
}

_HEADER_SYNONYMS: dict[str, tuple[str, ...]] = {
    "item_number": ("sl", "sr", "s.no", "sno", "item no", "item#", "serial", "code"),
    "description": ("description", "particular", "item name", "work item", "scope", "detail"),
    "quantity": ("qty", "quantity", "quant", "approx qty", "nos."),
    "unit": ("unit", "uom", "units", "per"),
    "estimated_rate": ("rate", "est. rate", "estimated rate", "unit rate", "schedule rate"),
    "estimated_amount": ("amount", "est. amount", "estimated amount", "total", "value"),
}

_NUM_CLEAN_RE = re.compile(r"[,\s₹$]|(?i:inr|rs\.?)")


@dataclass(slots=True)
class ParsedBoqItem:
    line_order: int
    section_name: str | None
    item_number: str | None
    description: str
    quantity: Decimal | None
    unit: str | None
    estimated_rate: Decimal | None
    estimated_amount: Decimal | None
    source_sheet: str | None
    source_row: int | None
    source_page: int | None
    extraction_confidence: float
    validation_flags: list[str] = field(default_factory=list)
    raw_row: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ParsedBoqDocument:
    file_type: str
    sheet_count: int
    page_count: int
    items: list[ParsedBoqItem]
    extraction_status: str
    validation_summary: dict[str, Any]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _parse_decimal(value: Any) -> tuple[Decimal | None, bool]:
    """Return (parsed_decimal, had_non_empty_unparseable_text)."""
    if value is None:
        return None, False
    if isinstance(value, bool):
        return None, True
    if isinstance(value, (int, float, Decimal)):
        try:
            d = Decimal(str(value))
            return (d if d.is_finite() else None), not d.is_finite()
        except InvalidOperation:
            return None, True
    raw = _clean_text(value)
    if not raw or raw in ("-", "—", "N/A", "n/a", "NA", "nil", "Nil"):
        return None, False
    cleaned = _NUM_CLEAN_RE.sub("", raw)
    if not cleaned:
        return None, True
    try:
        d = Decimal(cleaned)
        return (d if d.is_finite() else None), not d.is_finite()
    except InvalidOperation:
        return None, True


def _detect_header_map(row_values: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(row_values):
        low = cell.lower().strip()
        if not low:
            continue
        for field_name, synonyms in _HEADER_SYNONYMS.items():
            if field_name in mapping:
                continue
            if any(low == syn or syn in low for syn in synonyms):
                mapping[field_name] = idx
                break
    return mapping


def _is_total_or_summary_row(text: str) -> bool:
    low = text.lower().strip()
    return any(
        low.startswith(prefix)
        for prefix in ("total", "sub total", "subtotal", "grand total", "net total", "round off")
    )


def _normalize_unit(raw_unit: str | None) -> tuple[str | None, bool]:
    if not raw_unit:
        return None, False
    cleaned = _clean_text(raw_unit)
    if not cleaned:
        return None, False
    is_valid = cleaned.lower().rstrip(".") in _KNOWN_UNITS or cleaned.lower() in _KNOWN_UNITS
    return cleaned, is_valid


def _validate_and_score_items(items: list[ParsedBoqItem]) -> dict[str, Any]:
    seen_numbers: dict[str, int] = {}
    flagged_count = 0
    low_conf_count = 0
    duplicate_count = 0
    missing_qty_count = 0
    invalid_unit_count = 0
    negative_count = 0

    for item in items:
        flags = list(item.validation_flags)
        score = 1.0

        if item.item_number:
            key = f"{item.source_sheet or item.source_page or ''}:{item.item_number.lower()}"
            if key in seen_numbers:
                flags.append("duplicate_item_no")
                duplicate_count += 1
                score -= 0.25
            seen_numbers[key] = item.line_order

        if item.quantity is None:
            flags.append("missing_quantity")
            missing_qty_count += 1
            score -= 0.30
        elif item.quantity < 0:
            flags.append("negative_value")
            negative_count += 1
            score -= 0.40

        if item.unit:
            _, ok_unit = _normalize_unit(item.unit)
            if not ok_unit:
                flags.append("invalid_unit")
                invalid_unit_count += 1
                score -= 0.15
        else:
            flags.append("missing_unit")
            score -= 0.15

        if item.estimated_rate is not None and item.estimated_rate < 0:
            if "negative_value" not in flags:
                flags.append("negative_value")
                negative_count += 1
            score -= 0.40

        if item.estimated_amount is not None and item.estimated_amount < 0:
            if "negative_value" not in flags:
                flags.append("negative_value")
                negative_count += 1
            score -= 0.40

        if (
            item.quantity is not None
            and item.estimated_rate is not None
            and item.estimated_amount is not None
            and item.quantity >= 0
            and item.estimated_rate >= 0
        ):
            expected = item.quantity * item.estimated_rate
            diff = abs(expected - item.estimated_amount)
            tolerance = max(Decimal("1.00"), abs(expected) * Decimal("0.01"))
            if diff > tolerance:
                flags.append("amount_mismatch")
                score -= 0.20

        if "unparseable_number" in flags:
            score -= 0.25

        item.validation_flags = sorted(set(flags))
        item.extraction_confidence = round(max(0.05, min(1.0, score)), 2)
        if item.validation_flags:
            flagged_count += 1
        if item.extraction_confidence < 0.75:
            low_conf_count += 1

    return {
        "total_items": len(items),
        "flagged_items": flagged_count,
        "low_confidence_items": low_conf_count,
        "missing_quantities": missing_qty_count,
        "invalid_units": invalid_unit_count,
        "duplicate_items": duplicate_count,
        "negative_values": negative_count,
    }


def _extract_rows_to_items(
    *,
    rows: list[list[Any]],
    source_sheet: str | None,
    source_page: int | None,
    start_order: int,
) -> list[ParsedBoqItem]:
    items: list[ParsedBoqItem] = []
    header_map: dict[str, int] = {}
    current_section: str | None = None
    line_order = start_order

    for row_idx, raw_cells in enumerate(rows, start=1):
        text_cells = [_clean_text(c) for c in raw_cells]
        if not any(text_cells):
            continue

        if not header_map:
            candidate = _detect_header_map(text_cells)
            if "description" in candidate and (
                "quantity" in candidate or "estimated_rate" in candidate or "unit" in candidate
            ):
                header_map = candidate
            continue

        desc_idx = header_map.get("description")
        desc = text_cells[desc_idx] if desc_idx is not None and desc_idx < len(text_cells) else ""
        if not desc:
            continue
        if _is_total_or_summary_row(desc):
            continue

        item_no_idx = header_map.get("item_number")
        qty_idx = header_map.get("quantity")
        unit_idx = header_map.get("unit")
        rate_idx = header_map.get("estimated_rate")
        amt_idx = header_map.get("estimated_amount")

        item_no = (
            text_cells[item_no_idx]
            if item_no_idx is not None and item_no_idx < len(text_cells)
            else None
        ) or None
        raw_qty = raw_cells[qty_idx] if qty_idx is not None and qty_idx < len(raw_cells) else None
        raw_unit = (
            text_cells[unit_idx] if unit_idx is not None and unit_idx < len(text_cells) else None
        )
        raw_rate = (
            raw_cells[rate_idx] if rate_idx is not None and rate_idx < len(raw_cells) else None
        )
        raw_amt = raw_cells[amt_idx] if amt_idx is not None and amt_idx < len(raw_cells) else None

        qty, bad_qty = _parse_decimal(raw_qty)
        rate, bad_rate = _parse_decimal(raw_rate)
        amt, bad_amt = _parse_decimal(raw_amt)

        # Detect section headers (description present, no qty/rate/amount/unit)
        if qty is None and rate is None and amt is None and not raw_unit and not bad_qty:
            current_section = desc[:300]
            continue

        flags: list[str] = []
        if bad_qty or bad_rate or bad_amt:
            flags.append("unparseable_number")

        line_order += 1
        items.append(
            ParsedBoqItem(
                line_order=line_order,
                section_name=current_section,
                item_number=item_no,
                description=desc,
                quantity=qty,
                unit=raw_unit or None,
                estimated_rate=rate,
                estimated_amount=amt,
                source_sheet=source_sheet,
                source_row=row_idx,
                source_page=source_page,
                extraction_confidence=0.9,
                validation_flags=flags,
                raw_row={
                    str(col_idx): text_cells[col_idx]
                    for col_idx in range(len(text_cells))
                    if text_cells[col_idx]
                },
            )
        )
    return items


def parse_xlsx_boq(file_path: Path) -> ParsedBoqDocument:
    """Parse multi-sheet XLSX BOQ, propagating merged cell values safely."""
    import openpyxl  # type: ignore[import-untyped]

    wb = openpyxl.load_workbook(str(file_path), data_only=True, read_only=False)
    all_items: list[ParsedBoqItem] = []
    sheet_count = len(wb.sheetnames)
    non_boq_names = ("rate analysis", "read me", "readme", "summary", "instructions")
    try:
        for sheet_name in wb.sheetnames:
            low_name = sheet_name.lower().strip()
            if sheet_count > 1 and any(tok in low_name for tok in non_boq_names):
                continue
            ws = wb[sheet_name]
            max_row = ws.max_row or 0
            max_col = ws.max_column or 0
            if max_row == 0 or max_col == 0:
                continue

            # Materialize grid and propagate top-left value of merged ranges
            grid: list[list[Any]] = [
                [ws.cell(row=r, column=c).value for c in range(1, max_col + 1)]
                for r in range(1, max_row + 1)
            ]
            for merged_range in ws.merged_cells.ranges:
                top_val = grid[merged_range.min_row - 1][merged_range.min_col - 1]
                for r in range(merged_range.min_row - 1, merged_range.max_row):
                    for c in range(merged_range.min_col - 1, merged_range.max_col):
                        if grid[r][c] is None:
                            grid[r][c] = top_val

            all_items.extend(
                _extract_rows_to_items(
                    rows=grid,
                    source_sheet=sheet_name,
                    source_page=None,
                    start_order=len(all_items),
                )
            )
    finally:
        wb.close()

    summary = _validate_and_score_items(all_items)
    status = "parsed" if all_items and summary["flagged_items"] == 0 else "needs_review"
    if not all_items:
        status = "needs_review"
    return ParsedBoqDocument(
        file_type="xlsx",
        sheet_count=sheet_count,
        page_count=sheet_count,
        items=all_items,
        extraction_status=status,
        validation_summary=summary,
    )


def parse_xls_boq(file_path: Path) -> ParsedBoqDocument:
    """Parse legacy .xls BOQ workbooks via xlrd."""
    import xlrd  # type: ignore[import-untyped]

    wb = xlrd.open_workbook(str(file_path), formatting_info=False)
    all_items: list[ParsedBoqItem] = []
    sheet_count = wb.nsheets
    for sheet_idx in range(sheet_count):
        sheet = wb.sheet_by_index(sheet_idx)
        grid = [
            [sheet.cell_value(r, c) for c in range(sheet.ncols)] for r in range(sheet.nrows)
        ]
        all_items.extend(
            _extract_rows_to_items(
                rows=grid,
                source_sheet=sheet.name,
                source_page=None,
                start_order=len(all_items),
            )
        )

    summary = _validate_and_score_items(all_items)
    status = "parsed" if all_items and summary["flagged_items"] == 0 else "needs_review"
    return ParsedBoqDocument(
        file_type="xls",
        sheet_count=sheet_count,
        page_count=sheet_count,
        items=all_items,
        extraction_status=status,
        validation_summary=summary,
    )


def parse_pdf_boq(file_path: Path) -> ParsedBoqDocument:
    """Extract BOQ tables from PDF pages using PyMuPDF table detection."""
    import pymupdf

    all_items: list[ParsedBoqItem] = []
    pdf = pymupdf.open(str(file_path))  # type: ignore[no-untyped-call]
    page_count = len(pdf)
    try:
        for page_idx, page in enumerate(pdf, start=1):
            tables = page.find_tables()  # type: ignore[attr-defined]
            for tbl in tables.tables:
                rows = tbl.extract() or []
                if not rows:
                    continue
                all_items.extend(
                    _extract_rows_to_items(
                        rows=rows,
                        source_sheet=None,
                        source_page=page_idx,
                        start_order=len(all_items),
                    )
                )
    finally:
        pdf.close()

    summary = _validate_and_score_items(all_items)
    status = "parsed" if all_items and summary["flagged_items"] == 0 else "needs_review"
    return ParsedBoqDocument(
        file_type="pdf",
        sheet_count=1,
        page_count=page_count,
        items=all_items,
        extraction_status=status,
        validation_summary=summary,
    )


def parse_boq_file(file_path: Path, filename: str) -> ParsedBoqDocument:
    ext = Path(filename).suffix.lower()
    if ext == ".xlsx":
        return parse_xlsx_boq(file_path)
    if ext == ".xls":
        return parse_xls_boq(file_path)
    if ext == ".pdf":
        return parse_pdf_boq(file_path)
    raise ValueError(f"Unsupported BOQ file type '{ext}'. Allowed: .xlsx, .xls, .pdf.")
