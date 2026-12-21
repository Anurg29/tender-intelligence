from app.modules.eligibility.categorizer import classify_tender_category, extract_msme_signals


def test_classify_tender_categories_across_sectors() -> None:
    assert (
        classify_tender_category("Widening and Resurfacing of Bituminous Road")
        == "civil-construction"
    )
    assert (
        classify_tender_category("Supply of Solar Rooftop System and LED Street Lights")
        == "electrical-solar"
    )
    assert (
        classify_tender_category("Outsourced Housekeeping and Cleaning Services")
        == "housekeeping-manpower"
    )
    assert (
        classify_tender_category("Supply of Medical Diagnostic Reagents for Hospital")
        == "medical-healthcare"
    )
    assert classify_tender_category("Procurement of Cloud OCR Software") == "it-software"
    assert classify_tender_category("Miscellaneous Tender Notice") == "general"


def test_classify_uses_custom_category_master_keywords() -> None:
    db_keywords = {"water-pipeline": ("jal jeevan", "hdpe pipe")}
    assert (
        classify_tender_category(
            "Laying of HDPE Pipe under Jal Jeevan Mission",
            category_keywords=db_keywords,
        )
        == "water-pipeline"
    )


def test_extract_msme_signals() -> None:
    text = (
        "Estimated Cost: INR 45 Lakh. Earnest Money Deposit (EMD): Rs. 90,000. "
        "Registered MSME / Udyam bidders are exempted from EMD payment."
    )
    signals = extract_msme_signals(text)
    assert signals.is_msme_exempt is True
    assert signals.estimated_value_inr == 4_500_000
    assert signals.emd_amount_inr == 90_000
