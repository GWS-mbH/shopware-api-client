from typing import Annotated, Any

from pydantic import AwareDatetime, Field

from shopware_api_client.base import ApiModelBase
from shopware_api_client.endpoints.base_fields import IdField, RefersTo


class CustomEntityBase(ApiModelBase):
    _identifier: str = "custom_entity"

    name: str
    fields: list
    # Shopware returns a list when no flags are set and an object keyed by flag name
    # (e.g. {"admin-ui": {...}}) once the entity defines flags such as admin-ui.
    flags: list | dict[str, Any] | None = None
    app_id: Annotated[IdField | None, RefersTo("app")] = None
    plugin_id: IdField | None = None
    cms_aware: bool | None = None
    store_api_aware: bool | None = None
    custom_fields_aware: bool | None = None
    label_property: str | None = None
    deleted_at: AwareDatetime | None = Field(default=None)
