from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake.handler import contact_from, fields_payload


def test_contact_from_normalizes_parsed_fields() -> None:
    doc = ParsedDocument(
        document_id="doc_1",
        status="parsed",
        pages=["x"],
        fields={
            "name": ParsedField(value="امید کرمی", confidence=0.8),
            "email": ParsedField(value="Omid@Example.com", confidence=0.97),
            "phone": ParsedField(value="0912 777 8899", confidence=0.9),
        },
    )
    name, emails, phones = contact_from(doc)
    assert name == "امید کرمی"
    assert emails == ["omid@example.com"]
    assert phones == ["+989127778899"]
    assert fields_payload(doc)["email"]["confidence"] == 0.97


def test_contact_from_handles_missing_fields() -> None:
    doc = ParsedDocument(document_id="doc_2", status="parsed", pages=[], fields={})
    assert contact_from(doc) == (None, [], [])
