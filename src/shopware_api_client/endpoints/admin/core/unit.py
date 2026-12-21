from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.unit import UnitBase


class Unit(UnitBase, AdminModel["UnitEndpoint"]):
    products: Annotated[ManyRelation["Product"], Owned("unit_id")] = Field(default=...)


class UnitEndpoint(AdminEndpoint[Unit]):
    name = "unit"
    path = "/unit"
    model_class = Unit


from .product import Product  # noqa: E402
