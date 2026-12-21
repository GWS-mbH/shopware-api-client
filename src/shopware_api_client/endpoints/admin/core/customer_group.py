from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminEndpoint, AdminModel
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.customer_group import CustomerGroupBase


class CustomerGroup(CustomerGroupBase, AdminModel["CustomerGroupEndpoint"]):
    customers: Annotated[ManyRelation["Customer"], Owned("group_id")] = Field(default=...)
    sales_channels: Annotated[ManyRelation["SalesChannel"], Owned("customer_group_id")] = Field(default=...)
    registration_sales_channels: ManyRelation["SalesChannel"] = Field(default=...)


class CustomerGroupEndpoint(AdminEndpoint[CustomerGroup]):
    name = "customer_group"
    path = "/customer-group"
    model_class = CustomerGroup


from .customer import Customer  # noqa: E402
from .sales_channel import SalesChannel  # noqa: E402
