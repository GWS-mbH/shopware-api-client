from pydantic import Field

from shopware_api_client.base import AdminEndpoint, AdminModel
from shopware_api_client.endpoints.relations import ForeignRelation
from shopware_api_client.models.b2b_order_employee import B2bOrderEmployeeBase


class B2bOrderEmployee(B2bOrderEmployeeBase, AdminModel["B2bOrderEmployeeEndpoint"]):
    order: ForeignRelation["Order"] = Field(default=...)
    employee: ForeignRelation["B2bEmployee"] = Field(default=...)


class B2bOrderEmployeeEndpoint(AdminEndpoint[B2bOrderEmployee]):
    name = "b2b_order_employee"
    path = "/b2b-order-employee"
    model_class = B2bOrderEmployee


from ..core.order import Order  # noqa: E402
from .b2b_employee import B2bEmployee  # noqa: E402
