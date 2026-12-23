from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BeforeValidator, Field, StringConstraints, ValidationInfo

from shopware_api_client.fieldsets import FieldSetBase


def normalize_php_assoc_array(value: Any, info: ValidationInfo) -> dict[str, Any] | None:
    if isinstance(value, dict):
        return value
    elif isinstance(value, list):
        if len(value) > 0:
            raise ValueError("Expected an associative array, but got a non-empty list")
        return {}
    elif value is None:
        return {}
    else:
        raise ValueError(f"Expected an associative array, but got {type(value).__name__}")


@dataclass(frozen=True, slots=True)
class RefersTo:
    """
    Marks an IdField as a foreign key to `entity`
    entity must be thev value of the _identifier-field of the related Endpoint.
    """

    entity: str


@dataclass(frozen=True, slots=True)
class Owned:
    """
    Marks a one-to-many relation whose items belong to the parent and are written together with it.
    parent_field is the field on the related model which refers back to the parent.
    """

    parent_field: str


IdField = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
PhpAssocArray = Annotated[dict[str, Any], BeforeValidator(normalize_php_assoc_array)]


class Data(FieldSetBase):
    states: list[dict[str, Any]] | None = Field(default=None)
    zip_code: str | None = None
    from_zip_code: str | None = None
    to_zip_code: str | None = None


class Visibility(FieldSetBase):
    mobile: bool | None = None
    desktop: bool | None = None
    tablet: bool | None = None
