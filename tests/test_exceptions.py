import pytest
from httpx2 import Request, Response

from shopware_api_client.endpoints.admin import Unit
from shopware_api_client.exceptions import (
    SWAPIBadRequest,
    SWAPIError,
    SWAPIErrorList,
    SWAPIForeignKeyError,
    SWAPIInternalServerError,
    SWAPISqlDuplicateEntryError,
    SWAPISqlForeignKeyError,
)


class TestSWAPIError:
    orig_objs = [
        {"short_code": "test_1", "name": "Test_1"},
        Unit(short_code="test_2", name="Test_2"),
        Unit(short_code="test_3", name="Test_3"),
    ]

    def test__from_errors_400s(self) -> None:
        errors = [
            {
                "status": 400,
                "code": "TESTCODE_1",
                "detail": "Test error occurred",
                "source": {"pointer": "/body/0/short_code"},
            },
            {
                "status": 400,
                "code": "TESTCODE_2",
                "detail": "Another test error occurred",
                "source": {"pointer": "/body/1/nested/attr"},
            },
            {
                "status": 400,
                "code": "TESTCODE_3",
                "detail": "Another test error occurred",
            },
        ]
        response = Response(
            status_code=400,
            json={"errors": errors},
            request=Request("POST", "https://test.com/api/unit", extensions={"model_class": Unit}),
        )

        result = SWAPIError.from_errors(errors, response, self.orig_objs)

        assert isinstance(result, SWAPIErrorList)
        assert len(result.errors) == 3

        for i, error in enumerate(errors):
            for attr in "status", "code", "detail":
                assert getattr(result.errors[i], attr) == error[attr]

            assert result.errors[i].model_class is Unit

        assert result.errors[0].pointer_idx == 0
        assert result.errors[0].pointer_entity == "unit"
        assert result.errors[0].pointer_field == "short_code"
        assert result.errors[0].pointer_orig_obj == self.orig_objs[0]

        assert result.errors[1].pointer_idx == 1
        assert result.errors[1].pointer_entity == "unit"
        assert result.errors[1].pointer_field == "nested/attr"
        assert result.errors[1].pointer_orig_obj == self.orig_objs[1]

        assert result.errors[2].pointer_idx is None
        assert result.errors[2].pointer_entity is None
        assert result.errors[2].pointer_field is None
        assert result.errors[2].pointer_orig_obj is None

        assert all(type(error) is SWAPIBadRequest for error in result.errors)

    def test__from_errors_400_foreign_key(self) -> None:
        errors = [
            {
                "status": 400,
                "code": "FRAMEWORK__INVALID_FOREIGN_KEY_REFERENCE",
                "detail": 'The field "shortCode" on "unit" references a missing "foo" entity or version. Original error: '
                "An exception occurred while executing a query: SQLSTATE[23000]: Integrity constraint violation: 1452 ...",
                "source": {"pointer": "/body/1/shortCode"},
            }
        ]
        response = Response(
            status_code=400,
            json={"errors": errors},
            request=Request("POST", "https://test.com/api/unit", extensions={"model_class": Unit}),
        )

        result = SWAPIError.from_errors(errors, response, self.orig_objs)

        error = result.errors[0]
        assert isinstance(error, SWAPIForeignKeyError)
        assert isinstance(error, SWAPIBadRequest)
        assert error.pointer_idx == 1
        assert error.pointer_entity == "unit"
        assert error.pointer_field == "shortCode"

    @pytest.mark.parametrize(
        "errors, error_type",
        [
            (
                [
                    {
                        "status": 500,
                        "code": "TESTCODE_1",
                        "detail": "Test error occurred",
                    }
                ],
                SWAPIInternalServerError,
            ),
            (
                [
                    {
                        "status": 500,
                        "code": "1062",
                        "detail": "An exception occurred while executing a query: SQLSTATE[23000]: Duplicate Error: 1062 ...",
                    }
                ],
                SWAPISqlDuplicateEntryError,
            ),
            (
                [
                    {
                        "status": 500,
                        "code": "1452",
                        "detail": "An exception occurred while executing a query: SQLSTATE[23000]: Integrity constraint violation: 1452 ...",
                    }
                ],
                SWAPISqlForeignKeyError,
            ),
        ],
    )
    def test__from_errors_500s(self, errors: list[dict[str, str]], error_type: type[SWAPIInternalServerError]) -> None:
        response = Response(
            status_code=500,
            json={"errors": errors},
            request=Request("POST", "https://test.com/api/unit", extensions={"model_class": Unit}),
        )

        result = SWAPIError.from_errors(errors, response, self.orig_objs)

        assert isinstance(result, SWAPIErrorList)
        assert len(result.errors) == 1
        assert isinstance(result.errors[0], error_type)

        assert result.errors[0].status == errors[0]["status"]
        assert result.errors[0].code == errors[0]["code"]
        assert result.errors[0].detail == errors[0]["detail"]
        assert result.errors[0].model_class is Unit

        assert result.errors[0].pointer_idx is None
        assert result.errors[0].pointer_entity is None
        assert result.errors[0].pointer_field is None
        assert result.errors[0].pointer_orig_obj is None

    def test__from_response(self) -> None:
        request = Request("POST", "https://test.com/api/unit", extensions={"model_class": Unit})

        swapi_error = SWAPIError.from_response(Response(status_code=404, text="x", request=request), self.orig_objs)
        assert swapi_error.model_class is Unit
        assert swapi_error.request_objs == self.orig_objs

        request = Request("POST", "https://test.com/api/unit")
        swapi_error = SWAPIError.from_response(Response(status_code=404, text="x", request=request), self.orig_objs)
        assert swapi_error.model_class is None
        assert swapi_error.request_objs == self.orig_objs
