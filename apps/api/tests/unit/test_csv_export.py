import pytest

from kadr_api.services.privacy import csv_cell


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ('=HYPERLINK("http://evil")', '\'=HYPERLINK("http://evil")'),
        ("+98 912 000 0000", "'+98 912 000 0000"),
        ("-2+3", "'-2+3"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\tcmd", "'\tcmd"),
        ("Dara Kamali", "Dara Kamali"),
        ("دارا کمالی", "دارا کمالی"),
        ("", ""),
        (None, ""),
        (42, "42"),
    ],
)
def test_cells_that_spreadsheets_would_run_are_neutralised(raw: object, safe: str) -> None:
    assert csv_cell(raw) == safe
