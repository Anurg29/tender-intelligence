from app.modules.documents.chunker import chunk_pages_structured


def test_structure_aware_chunks_keep_heading_and_sentence_boundaries() -> None:
    page = (
        "1. Eligibility Criteria\n"
        "The bidder must submit a valid GST certificate. "
        "The bidder must have an average annual turnover of INR 50 lakh.\n"
        "2. Earnest Money Deposit\n"
        "MSME bidders with a valid Udyam registration are exempt from EMD."
    )
    chunks = chunk_pages_structured(
        [(7, page)],
        source_url="https://example.test/tender.pdf",
        max_chars=120,
        overlap_chars=20,
    )

    assert len(chunks) >= 2
    assert all(chunk["page_number"] == 7 for chunk in chunks)
    assert any(chunk["section_path"] == "1. Eligibility Criteria" for chunk in chunks)
    assert any(chunk["section_path"] == "2. Earnest Money Deposit" for chunk in chunks)
    assert all(
        chunk["metadata"]["source_url"] == "https://example.test/tender.pdf" for chunk in chunks
    )
    assert any("GST certificate." in chunk["content"] for chunk in chunks)
