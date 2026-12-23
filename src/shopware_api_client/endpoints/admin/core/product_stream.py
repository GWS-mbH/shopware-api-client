from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.product_stream import ProductStreamBase


class ProductStream(ProductStreamBase, AdminModel["ProductStreamEndpoint"]):
    product_cross_sellings: Annotated[ManyRelation["ProductCrossSelling"], Owned("product_stream_id")] = Field(
        default=...
    )
    product_exports: Annotated[ManyRelation["ProductExport"], Owned("product_stream_id")] = Field(default=...)
    categories: Annotated[ManyRelation["Category"], Owned("product_stream_id")] = Field(default=...)
    filters: Annotated[ManyRelation["ProductStreamFilter"], Owned("product_stream_id")] = Field(default=...)


class ProductStreamEndpoint(AdminEndpoint[ProductStream]):
    name = "product_stream"
    path = "/product-stream"
    model_class = ProductStream


from .category import Category  # noqa: E402
from .product_cross_selling import ProductCrossSelling  # noqa: E402
from .product_export import ProductExport  # noqa: E402
from .product_stream_filter import ProductStreamFilter  # noqa: E402
