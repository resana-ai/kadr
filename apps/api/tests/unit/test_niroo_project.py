import pytest
from pydantic import ValidationError

from kadr_api.services.niroo import NirooProject, budget


@pytest.mark.parametrize(
    "change",
    [
        {"city": "https://example.org"},
        {"title": "Barista ۰۹۱۲"},
        {"title": "Barista owner@example.org"},
        {"title": "Barista\nContact"},
        {"headcount": 0},
        {"headcount": True},
        {"hire_id": "../hire_0123456789"},
        {"user_id": "agent_0123456789"},
        {"applicants": []},
        {"description_fa": "Private notes"},
        {"status": "open"},
        {"salary_min": -1},
        {"salary_min": 300_000_000, "salary_max": 200_000_000},
        {"salary_min": "200000000"},
    ],
)
def test_project_import_rejects_unsafe_fields(change: dict[str, object]) -> None:
    valid = {
        "title": "مهندس نرم‌افزار",
        "city": "تهران",
        "hire_id": "hire_0123456789",
        "user_id": "usr_0123456789",
        "employment_type": "part_time",
        "headcount": 1,
    }
    assert NirooProject.model_validate(valid).model_dump(exclude_unset=True) == valid
    with pytest.raises(ValidationError):
        NirooProject.model_validate({**valid, **change})


def test_the_budget_the_owner_reviewed_becomes_the_pay_range_of_the_job() -> None:
    project = NirooProject(
        title="Barista",
        city="Shiraz",
        hire_id="hire_0123456789",
        user_id="usr_0123456789",
        employment_type="full_time",
        headcount=2,
        salary_min=200_000_000,
        salary_max=260_000_000,
    )
    salary = budget(project)
    assert salary is not None
    assert salary.min is not None
    assert salary.max is not None
    assert (salary.min.amount, salary.max.amount) == (200_000_000, 260_000_000)
    assert salary.visible is False
    assert budget(project.model_copy(update={"salary_min": None, "salary_max": None})) is None
