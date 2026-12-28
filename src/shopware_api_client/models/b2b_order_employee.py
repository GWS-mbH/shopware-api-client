from typing import Annotated

from shopware_api_client.base import ApiModelBase
from shopware_api_client.endpoints.base_fields import IdField, RefersTo


class B2bOrderEmployeeBase(ApiModelBase):
    _identifier: str = "b2b_order_employee"

    order_id: Annotated[IdField, RefersTo("order")]
    order_version_id: IdField | None = None
    employee_id: Annotated[IdField | None, RefersTo("b2b_employee")] = None
    first_name: str
    last_name: str
