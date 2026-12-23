from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.salutation import SalutationBase


class Salutation(SalutationBase, AdminModel["SalutationEndpoint"]):
    customers: Annotated[ManyRelation["Customer"], Owned("salutation_id")] = Field(default=...)
    customer_addresses: Annotated[ManyRelation["CustomerAddress"], Owned("salutation_id")] = Field(default=...)
    order_customers: Annotated[ManyRelation["OrderCustomer"], Owned("salutation_id")] = Field(default=...)
    order_addresses: Annotated[ManyRelation["OrderAddress"], Owned("salutation_id")] = Field(default=...)

    """
    Todo:
    newsletter_recipients[NewsletterRecipient]
    """


class SalutationEndpoint(AdminEndpoint[Salutation]):
    name = "salutation"
    path = "/salutation"
    model_class = Salutation


from .customer import Customer  # noqa: E402
from .customer_address import CustomerAddress  # noqa: E402
from .order_address import OrderAddress  # noqa: E402
from .order_customer import OrderCustomer  # noqa: E402
