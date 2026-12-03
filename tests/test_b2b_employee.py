import pytest
from pydantic import ValidationError

from shopware_api_client.endpoints.admin import B2bEmployee

LANGUAGE_ID = "1" * 32
EMPLOYEE_ID = "2" * 32


def _employee(**kwargs: object) -> B2bEmployee:
    return B2bEmployee(language_id=LANGUAGE_ID, first_name="Max", last_name="Muster", email="max@example.com", **kwargs)  # type: ignore[arg-type]


class TestB2bEmployeeStatus:
    def test_payload_contains_status_and_no_active(self) -> None:
        payload = _employee(id=EMPLOYEE_ID, status="inactive").model_dump(
            by_alias=True, mode="json", exclude_unset=True
        )

        assert payload["status"] == "inactive"
        assert "active" not in payload

    def test_parses_response_status(self) -> None:
        employee = B2bEmployee(
            **{
                "id": EMPLOYEE_ID,
                "languageId": LANGUAGE_ID,
                "firstName": "Max",
                "lastName": "Muster",
                "email": "max@example.com",
                "status": "invitation-expired",
            }
        )

        assert employee.status == "invitation-expired"

    def test_rejects_unknown_status(self) -> None:
        with pytest.raises(ValidationError):
            _employee(status="enabled")
