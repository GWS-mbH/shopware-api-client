from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ForeignRelation, ManyRelation
from shopware_api_client.models.cms_page import CmsPageBase


class CmsPage(CmsPageBase, AdminModel["CmsPageEndpoint"]):
    sections: Annotated[ManyRelation["CmsSection"], Owned("page_id")] = Field(default=...)
    preview_media: ForeignRelation["Media"] = Field(default=...)
    categories: Annotated[ManyRelation["Category"], Owned("cms_page_id")] = Field(default=...)
    landing_pages: Annotated[ManyRelation["LandingPage"], Owned("cms_page_id")] = Field(default=...)
    home_sales_channels: Annotated[ManyRelation["SalesChannel"], Owned("home_cms_page_id")] = Field(default=...)
    products: Annotated[ManyRelation["Product"], Owned("cms_page_id")] = Field(default=...)


class CmsPageEndpoint(AdminEndpoint[CmsPage]):
    name = "cms_page"
    path = "/cms-page"
    model_class = CmsPage


from .category import Category  # noqa: E402
from .cms_section import CmsSection  # noqa: E402
from .landing_page import LandingPage  # noqa: E402
from .media import Media  # noqa: E402
from .product import Product  # noqa: E402
from .sales_channel import SalesChannel  # noqa: E402
