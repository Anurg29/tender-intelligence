from decimal import Decimal
from pathlib import Path

import pytest

from app.modules.boq.calculator import calculate_quotation, compute_rate_from_breakdown
from app.modules.boq.parser import (
    _extract_rows_to_items,
    _validate_and_score_items,
    parse_pdf_boq,
    parse_xlsx_boq,
)


def test_validation_flags_missing_qty_invalid_unit_duplicate_and_negative() -> None:
    rows = [
        ["Sl No", "Description", "Qty", "Unit", "Est Rate", "Est Amount"],
        ["SECTION A - ELECTRICAL WORKS", "", "", "", "", ""],
        ["1", "LED Street Light 60W", 10, "Nos", 2500, 25000],
        ["1", "Duplicate item LED", None, "weirdunit", 1000, 5000],
        ["2", "Negative rate item", -5, "Nos", -100, 500],
    ]
    items = _extract_rows_to_items(
        rows=rows, source_sheet="Sheet1", source_page=None, start_order=0
    )
    summary = _validate_and_score_items(items)
    assert len(items) == 3
    assert items[0].section_name == "SECTION A - ELECTRICAL WORKS"
    assert items[0].validation_flags == []
    assert "duplicate_item_no" in items[1].validation_flags
    assert "missing_quantity" in items[1].validation_flags
    assert "invalid_unit" in items[1].validation_flags
    assert "negative_value" in items[2].validation_flags
    assert summary["flagged_items"] == 2
    assert summary["missing_quantities"] == 1
    assert summary["invalid_units"] == 1
    assert summary["duplicate_items"] == 1
    assert summary["negative_values"] == 1


def test_decimal_quotation_tax_exclusive_discount_charge_and_rounding() -> None:
    buildup = compute_rate_from_breakdown(
        material_cost=Decimal("100"),
        labour_cost=Decimal("50"),
        equipment_cost=Decimal("30"),
        other_direct_cost=Decimal("20"),
        overhead_percent=Decimal("10"),
        profit_margin_percent=Decimal("5"),
    )
    assert buildup == Decimal("231.0000")

    res = calculate_quotation(
        line_inputs=[
            {
                "quantity": Decimal("10.5"),
                "material_cost": Decimal("100"),
                "labour_cost": Decimal("50"),
                "equipment_cost": Decimal("30"),
                "other_direct_cost": Decimal("20"),
                "overhead_percent": Decimal("10"),
                "profit_margin_percent": Decimal("5"),
                "quoted_rate": None,
                "tax_rate_percent": Decimal("0"),
            },
            {
                "quantity": Decimal("2"),
                "quoted_rate": None,
                "tax_rate_percent": None,
            },
        ],
        adjustment_inputs=[
            ("discount", "Early Bid Discount", "percent", Decimal("5")),
            ("charge", "Freight", "fixed", Decimal("100")),
            ("tax", "Configured GST", "percent", Decimal("18")),
        ],
        is_tax_inclusive=False,
        rounding_mode="nearest_10",
    )
    # 10.5 * 231 = 2425.50; empty rate stays 0.00 (never invented!)
    assert res.subtotal_amount == Decimal("2425.50")
    assert res.discount_total == Decimal("121.28")
    assert res.additional_charges_total == Decimal("100.00")
    assert res.taxable_amount == Decimal("2404.22")
    assert res.tax_total == Decimal("432.76")
    assert res.grand_total == Decimal("2840.00")
    assert res.rounding_adjustment == Decimal("3.02")


def test_decimal_quotation_tax_inclusive() -> None:
    res = calculate_quotation(
        line_inputs=[
            {
                "quantity": Decimal("1"),
                "quoted_rate": Decimal("118"),
                "tax_rate_percent": Decimal("18"),
            }
        ],
        adjustment_inputs=[],
        is_tax_inclusive=True,
        rounding_mode="none",
    )
    assert res.subtotal_amount == Decimal("100.00")
    assert res.tax_total == Decimal("18.00")
    assert res.grand_total == Decimal("118.00")


def test_xlsx_multi_sheet_and_merged_cells_parsing(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Civil"
    ws1.append(["Sl No", "Description", "Qty", "Unit", "Est Rate", "Est Amount"])
    ws1.append(["1", "PCC Concrete Work", 12, "Cum", 4500, 54000])
    ws1.merge_cells("B2:B2")

    ws2 = wb.create_sheet("Electrical")
    ws2.append(["Item No", "Description", "Quantity", "Unit", "Rate", "Amount"])
    ws2.append(["E1", "Copper Cable 4C", 100, "Mtr", 250, 25000])

    xlsx_path = tmp_path / "sample_boq.xlsx"
    wb.save(xlsx_path)
    wb.close()

    parsed = parse_xlsx_boq(xlsx_path)
    assert parsed.sheet_count == 2
    assert len(parsed.items) == 2
    assert parsed.items[0].source_sheet == "Civil"
    assert parsed.items[1].source_sheet == "Electrical"
    assert parsed.extraction_status == "parsed"


def test_pdf_boq_parser_returns_document_without_crashing(tmp_path: Path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Sample tender PDF without structured grid")
    pdf_path = tmp_path / "empty_boq.pdf"
    doc.save(str(pdf_path))
    doc.close()

    parsed = parse_pdf_boq(pdf_path)
    assert parsed.file_type == "pdf"
    assert parsed.page_count == 1
    assert parsed.extraction_status == "needs_review"
