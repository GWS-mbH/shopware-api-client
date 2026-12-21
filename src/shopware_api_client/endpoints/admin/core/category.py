from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminEndpoint, AdminModel
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ForeignRelation, ManyRelation
from shopware_api_client.models.category import CategoryBase


class Category(CategoryBase, AdminModel["CategoryEndpoint"]):
    parent: ForeignRelation["Category"] = Field(default=...)
    children: Annotated[ManyRelation["Category"], Owned("parent_id")] = Field(default=...)
    media: ForeignRelation["Media"] = Field(default=...)
    products: ManyRelation["Product"] = Field(default=...)
    nested_products: ManyRelation["Product"] = Field(default=...)
    tags: ManyRelation["Tag"] = Field(default=...)
    cms_page: ForeignRelation["CmsPage"] = Field(default=...)
    product_stream: ForeignRelation["ProductStream"] = Field(default=...)
    navigation_sales_channels: Annotated[ManyRelation["SalesChannel"], Owned("navigation_category_id")] = Field(
        default=...
    )
    footer_sales_channels: Annotated[ManyRelation["SalesChannel"], Owned("footer_category_id")] = Field(default=...)
    service_sales_channels: Annotated[ManyRelation["SalesChannel"], Owned("service_category_id")] = Field(default=...)
    main_categories: Annotated[ManyRelation["MainCategory"], Owned("category_id")] = Field(default=...)
    seo_urls: Annotated[ManyRelation["SeoUrl"], Owned("foreign_key")] = Field(default=...)


class CategoryEndpoint(AdminEndpoint[Category]):
    name = "category"
    path = "/category"
    model_class = Category


from .cms_page import CmsPage  # noqa: E402
from .main_category import MainCategory  # noqa: E402
from .media import Media  # noqa: E402
from .product import Product  # noqa: E402
from .product_stream import ProductStream  # noqa: E402
from .sales_channel import SalesChannel  # noqa: E402
from .seo_url import SeoUrl  # noqa: E402
from .tag import Tag  # noqa: E402
