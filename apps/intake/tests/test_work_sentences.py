import pytest

from kadr_common.platform import ParsedDocument, ParsedField
from kadr_intake.resume_fields import resume_fields


@pytest.mark.parametrize("method", ["ocr", "text"])
@pytest.mark.parametrize("heading", ["Work Experience", "Employment History", "EXPERIENCE:"])
@pytest.mark.parametrize(
    ("entry", "role", "company", "start", "end"),
    [
        (
            "Project Manager at Willow Labs from 2018 to 2022",
            "Project Manager",
            "Willow Labs",
            "2018",
            "2022",
        ),
        (
            "Customer Experience Designer at Seven Hills from 2018 to 2022",
            "Customer Experience Designer",
            "Seven Hills",
            "2018",
            "2022",
        ),
        ("Site Lead at Midway from 2015 to 2020", "Site Lead", "Midway", "2015", "2020"),
        (
            "Line Editor at Copper & Pine from 2022 – Present.",
            "Line Editor",
            "Copper & Pine",
            "2022",
            "Present",
        ),
        (
            "QA specialist AT Northwind Co. FROM 2001 TO 2004",
            "QA specialist",
            "Northwind Co.",
            "2001",
            "2004",
        ),
    ],
)
def test_exact_english_entry_belongs_to_the_declared_work_section(
    method: str, heading: str, entry: str, role: str, company: str, start: str, end: str
) -> None:
    page = f"Full Name: Jamie White\n{heading}\n{entry}\nEducation\nAssociate at Redwood from 2017 to 2024"
    doc = ParsedDocument(status="parsed", method=method, document_id="entry", pages=[page])
    field = resume_fields(doc)["experience"]
    assert field.value == [{"title": role, "company": company, "from": start, "to": end}]
    assert field.confidence <= 0.6
    assert not doc.fields
    assert doc.pages == [page]


@pytest.mark.parametrize(
    "entry",
    [
        "Site Lead at Midway from 201 to 2020",
        "Site Lead at Midway from 2021 to 2020",
        "Site Lead at Midway from 1397 to 2020",
        "Site Lead at Midway from 2000 to 2099",
        "Site Lead at Midway at Belfast from 2010 to 2013",
        "Site Lead from jobs at Midway from 2010 to 2013",
        "Site Lead at Midway from 2010 to 2013 and later",
        "Site Lead at Midway from 2010 to 2013 to 2017",
        "Site Lead | at Midway from 2010 to 2013",
        "Site Lead at Midway from 2010 to 2013, York",
        "Site Lead at Midway from 2010 to 2013. Another sentence.",
        "Site Lead at Midway 2001 from 2010 to 2013",
        "I worked at Midway from 2010 to 2013",
        "Education at Midway from 2010 to 2013",
        "Skills\nInstructor at Midway from 2015 to 2019",
        "Title: Site Lead at Midway from 2015 to 2019",
        "North at North from 2015 to 2019",
        "Role at Employer from 2015 to 2019",
        "Clerk at post@example.test from 2015 to 2019",
    ],
)
def test_ambiguous_line_does_not_create_an_english_role(entry: str) -> None:
    doc = ParsedDocument(
        status="parsed", method="text", document_id="entry", pages=["Experience\n" + entry]
    )
    assert "experience" not in resume_fields(doc)


@pytest.mark.parametrize("method", ["ocr", "text"])
def test_no_cross_page_or_manual_overwrite(method: str) -> None:
    line = "Site Lead at Midway from 2015 to 2020"
    doc = ParsedDocument(
        status="parsed", method=method, document_id="entry", pages=["Experience", line]
    )
    assert "experience" not in resume_fields(doc)
    manual = ParsedField(value=[], source="manual", confidence=1.0)
    doc.fields["experience"] = manual
    doc.pages = ["Employment history\n" + line]
    assert resume_fields(doc)["experience"] == manual


@pytest.mark.parametrize(
    "entry",
    [
        "Master of Science at Valley University from 2014 to 2017",
        "Certificate in Editing at Valley Institute from 2015 to 2017",
        "BSc at Valley University from 2013 to 2017",
        "Diploma at Valley College from 2017 to 2019",
        "I volunteered at Valley College from 2017 to 2019",
        "Skills at Valley Co. from 2018 to 2019",
        "Teller at Education from 2019 to 2020",
        "Certifications:\nWriting at Valley College from 2016 to 2017",
        "TRAINING\nFinance at Valley College from 2016 to 2017",
        "Academic Background:\nTechnical Writing at Valley College from 2016 to 2017",
        "Training:\n\nFinance at Valley College from 2016 to 2017",
        "Research interests:\nEditing at Valley College from 2016 to 2017",
    ],
)
def test_qualifications_and_other_sections_are_not_employment(entry: str) -> None:
    doc = ParsedDocument(
        status="parsed", method="text", document_id="study", pages=["Experience\n" + entry]
    )
    assert "experience" not in resume_fields(doc)


def test_supplied_identity_and_career_take_priority_over_a_sentence() -> None:
    name = ParsedField(value="Rae Hoy", source="manual", confidence=1)
    position = ParsedField(
        value=[{"title": "Writer", "company": "Lime Tree", "from": "2010", "to": "2012"}],
        source="manual",
        confidence=1,
    )
    doc = ParsedDocument(
        status="parsed",
        method="ocr",
        document_id="mixed",
        pages=["Name: Tracey Fry\nExperience\nTrainer at Oak Workshop from 2018 to 2020"],
        fields={"experience": position, "name": name},
    )
    assert resume_fields(doc) == {"experience": position, "name": name}


def test_mixed_entries_are_deduplicated_and_remain_in_source_order() -> None:
    item = "Train Operator at North Rail from 2015-2018"
    doc = ParsedDocument(
        status="parsed",
        method="text",
        document_id="mixed",
        pages=[
            f"Work experience\n{item}\n{item}\nGuide | Isles Tours | 2019 - 2021\nEducation\nWriting at Lake Union from 2016 to 2021"
        ],
    )
    assert resume_fields(doc)["experience"].value == [
        {"title": "Train Operator", "company": "North Rail", "from": "2015", "to": "2018"},
        {"title": "Guide", "company": "Isles Tours", "from": "2019", "to": "2021"},
    ]
