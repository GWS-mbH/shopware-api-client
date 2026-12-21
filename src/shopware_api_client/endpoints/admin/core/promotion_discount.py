from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ForeignRelation, ManyRelation
from shopware_api_client.models.promotion_discount import PromotionDiscountBase


class PromotionDiscount(PromotionDiscountBase, AdminModel["PromotionDiscountEndpoint"]):
    promotion: ForeignRelation["Promotion"] = Field(default=...)
    discount_rules: ManyRelation["Rule"] = Field(default=...)
    promotion_discount_prices: Annotated[ManyRelation["PromotionDiscountPrices"], Owned("discount_id")] = Field(
        default=...
    )


class PromotionDiscountEndpoint(AdminEndpoint[PromotionDiscount]):
    name = "promotion_discount"
    path = "/promotion-discount"
    model_class = PromotionDiscount


from .promotion import Promotion  # noqa: E402
from .promotion_discount_prices import PromotionDiscountPrices  # noqa: E402
from .rule import Rule  # noqa: E402
