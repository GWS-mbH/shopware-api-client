from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ForeignRelation, ManyRelation
from shopware_api_client.models.country_state import CountryStateBase


class CountryState(CountryStateBase, AdminModel["CountryStateEndpoint"]):
    country: ForeignRelation["Country"] = Field(default=...)
    customer_addresses: Annotated[ManyRelation["CustomerAddress"], Owned("country_state_id")] = Field(default=...)
    order_addresses: Annotated[ManyRelation["OrderAddress"], Owned("country_state_id")] = Field(default=...)


class CountryStateEndpoint(AdminEndpoint[CountryState]):
    name = "country_state"
    path = "/country_state"
    model_class = CountryState


from .country import Country  # noqa: E402
from .customer_address import CustomerAddress  # noqa: E402
from .order_address import OrderAddress  # noqa: E402
