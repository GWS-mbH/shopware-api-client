from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.currency import CurrencyBase


class Currency(CurrencyBase, AdminModel["CurrencyEndpoint"]):
    sales_channel_default_assignments: Annotated[ManyRelation["SalesChannel"], Owned("currency_id")] = Field(
        default=...
    )
    orders: Annotated[ManyRelation["Order"], Owned("currency_id")] = Field(default=...)
    sales_channels: ManyRelation["SalesChannel"] = Field(default=...)
    sales_channel_domains: Annotated[ManyRelation["SalesChannelDomain"], Owned("currency_id")] = Field(default=...)
    promotion_discount_prices: Annotated[ManyRelation["PromotionDiscountPrices"], Owned("currency_id")] = Field(
        default=...
    )
    product_exports: Annotated[ManyRelation["ProductExport"], Owned("currency_id")] = Field(default=...)
    country_roundings: Annotated[ManyRelation["CurrencyCountryRounding"], Owned("currency_id")] = Field(default=...)


class CurrencyEndpoint(AdminEndpoint[Currency]):
    name = "currency"
    path = "/currency"
    model_class = Currency


from .currency_country_rounding import CurrencyCountryRounding  # noqa: E402
from .order import Order  # noqa: E402
from .product_export import ProductExport  # noqa: E402
from .promotion_discount_prices import PromotionDiscountPrices  # noqa: E402
from .sales_channel import SalesChannel  # noqa: E402
from .sales_channel_domain import SalesChannelDomain  # noqa: E402
