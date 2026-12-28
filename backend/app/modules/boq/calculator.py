"""Exact Decimal quotation calculation engine (no hardcoded tax rates or defaults)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_TWO = Decimal("0.01")
_FOUR = Decimal("0.0001")
_HUNDRED = Decimal("100")


def q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO, rounding=ROUND_HALF_UP)


def q4(value: Decimal) -> Decimal:
    return value.quantize(_FOUR, rounding=ROUND_HALF_UP)


def compute_rate_from_breakdown(
    *,
    material_cost: Decimal,
    labour_cost: Decimal,
    equipment_cost: Decimal,
    other_direct_cost: Decimal,
    overhead_percent: Decimal,
    profit_margin_percent: Decimal,
) -> Decimal:
    """Compute unit rate from user-supplied cost components only."""
    direct = material_cost + labour_cost + equipment_cost + other_direct_cost
    with_overhead = direct * (Decimal("1") + (overhead_percent / _HUNDRED))
    with_profit = with_overhead * (Decimal("1") + (profit_margin_percent / _HUNDRED))
    return q4(with_profit)


@dataclass(slots=True)
class CalculatedLine:
    computed_rate_buildup: Decimal | None
    effective_quoted_rate: Decimal | None
    item_amount: Decimal
    tax_amount: Decimal


@dataclass(slots=True)
class CalculatedAdjustment:
    adjustment_type: str
    label: str
    calc_mode: str
    value: Decimal
    computed_amount: Decimal


@dataclass(slots=True)
class CalculatedTotals:
    subtotal_amount: Decimal
    discount_total: Decimal
    additional_charges_total: Decimal
    taxable_amount: Decimal
    tax_total: Decimal
    rounding_adjustment: Decimal
    grand_total: Decimal
    lines: list[CalculatedLine]
    adjustments: list[CalculatedAdjustment]


def _apply_rounding(amount: Decimal, rounding_mode: str) -> tuple[Decimal, Decimal]:
    if rounding_mode == "nearest_1":
        rounded = amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return q2(rounded), q2(rounded - amount)
    if rounding_mode == "nearest_10":
        rounded = (amount / Decimal("10")).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * Decimal(
            "10"
        )
        return q2(rounded), q2(rounded - amount)
    if rounding_mode == "nearest_100":
        rounded = (amount / Decimal("100")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        ) * Decimal("100")
        return q2(rounded), q2(rounded - amount)
    return q2(amount), Decimal("0.00")


def calculate_quotation(
    *,
    line_inputs: list[dict[str, Decimal | None]],
    adjustment_inputs: list[tuple[str, str, str, Decimal]],
    is_tax_inclusive: bool,
    rounding_mode: str = "none",
) -> CalculatedTotals:
    """Calculate line amounts, discounts, charges, configurable taxes, rounding & grand total.

    `line_inputs` items contain:
      quantity, material_cost, labour_cost, equipment_cost, other_direct_cost,
      overhead_percent, profit_margin_percent, quoted_rate, tax_rate_percent.

    `adjustment_inputs` items are tuples of (adjustment_type, label, calc_mode, value).
    """
    lines: list[CalculatedLine] = []
    subtotal_excl_tax = Decimal("0.00")
    line_tax_total = Decimal("0.00")

    for inp in line_inputs:
        qty = inp.get("quantity")
        mat = inp.get("material_cost") or Decimal("0")
        lab = inp.get("labour_cost") or Decimal("0")
        eqp = inp.get("equipment_cost") or Decimal("0")
        oth = inp.get("other_direct_cost") or Decimal("0")
        ovh = inp.get("overhead_percent") or Decimal("0")
        prf = inp.get("profit_margin_percent") or Decimal("0")
        direct_sum = mat + lab + eqp + oth
        buildup = (
            compute_rate_from_breakdown(
                material_cost=mat,
                labour_cost=lab,
                equipment_cost=eqp,
                other_direct_cost=oth,
                overhead_percent=ovh,
                profit_margin_percent=prf,
            )
            if direct_sum > 0
            else None
        )
        quoted_rate = inp.get("quoted_rate")
        effective_rate = quoted_rate if quoted_rate is not None else buildup
        tax_pct = inp.get("tax_rate_percent") or Decimal("0")

        if qty is None or effective_rate is None:
            lines.append(
                CalculatedLine(
                    computed_rate_buildup=buildup,
                    effective_quoted_rate=effective_rate,
                    item_amount=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                )
            )
            continue

        gross = q2(qty * effective_rate)
        if is_tax_inclusive and tax_pct > 0:
            divisor = Decimal("1") + (tax_pct / _HUNDRED)
            base_amount = q2(gross / divisor)
            tax_amount = q2(gross - base_amount)
        else:
            base_amount = gross
            tax_amount = q2(base_amount * (tax_pct / _HUNDRED)) if tax_pct > 0 else Decimal("0.00")

        subtotal_excl_tax += base_amount
        line_tax_total += tax_amount
        lines.append(
            CalculatedLine(
                computed_rate_buildup=buildup,
                effective_quoted_rate=effective_rate,
                item_amount=base_amount,
                tax_amount=tax_amount,
            )
        )

    calc_adjustments: list[CalculatedAdjustment] = []
    discount_total = Decimal("0.00")
    charges_total = Decimal("0.00")
    adj_tax_total = Decimal("0.00")

    # Pass 1: discounts
    for adj_type, label, calc_mode, value in adjustment_inputs:
        if adj_type != "discount":
            continue
        amt = q2(subtotal_excl_tax * (value / _HUNDRED)) if calc_mode == "percent" else q2(value)
        discount_total += amt
        calc_adjustments.append(CalculatedAdjustment(adj_type, label, calc_mode, value, amt))

    after_discount = max(Decimal("0.00"), subtotal_excl_tax - discount_total)

    # Pass 2: additional charges
    for adj_type, label, calc_mode, value in adjustment_inputs:
        if adj_type != "charge":
            continue
        amt = q2(after_discount * (value / _HUNDRED)) if calc_mode == "percent" else q2(value)
        charges_total += amt
        calc_adjustments.append(CalculatedAdjustment(adj_type, label, calc_mode, value, amt))

    taxable_amount = q2(after_discount + charges_total)

    # Pass 3: document-level configurable taxes (e.g., CGST/SGST/IGST entered by user)
    for adj_type, label, calc_mode, value in adjustment_inputs:
        if adj_type != "tax":
            continue
        amt = q2(taxable_amount * (value / _HUNDRED)) if calc_mode == "percent" else q2(value)
        adj_tax_total += amt
        calc_adjustments.append(CalculatedAdjustment(adj_type, label, calc_mode, value, amt))

    total_tax = q2(line_tax_total + adj_tax_total)
    unrounded_grand = q2(taxable_amount + total_tax)
    grand_total, rounding_adj = _apply_rounding(unrounded_grand, rounding_mode)

    return CalculatedTotals(
        subtotal_amount=q2(subtotal_excl_tax),
        discount_total=q2(discount_total),
        additional_charges_total=q2(charges_total),
        taxable_amount=taxable_amount,
        tax_total=total_tax,
        rounding_adjustment=rounding_adj,
        grand_total=grand_total,
        lines=lines,
        adjustments=calc_adjustments,
    )
