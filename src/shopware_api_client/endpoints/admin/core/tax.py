from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.tax import TaxBase


class Tax(TaxBase, AdminModel["TaxEndpoint"]):
    products: Annotated[ManyRelation["Product"], Owned("tax_id")] = Field(default=...)
    rules: Annotated[ManyRelation["TaxRule"], Owned("tax_id")] = Field(default=...)
    shipping_methods: Annotated[ManyRelation["ShippingMethod"], Owned("tax_id")] = Field(default=...)


class TaxEndpoint(AdminEndpoint[Tax]):
    name = "tax"
    path = "/tax"
    model_class = Tax


from .product import Product  # noqa: E402
from .shipping_method import ShippingMethod  # noqa: E402
from .tax_rule import TaxRule  # noqa: E402
