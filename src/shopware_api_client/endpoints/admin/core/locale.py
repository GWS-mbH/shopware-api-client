from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.locale import LocaleBase


class Locale(LocaleBase, AdminModel["LocaleEndpoint"]):
    languages: Annotated[ManyRelation["Language"], Owned("locale_id")] = Field(default=...)
    users: Annotated[ManyRelation["User"], Owned("locale_id")] = Field(default=...)


class LocaleEndpoint(AdminEndpoint[Locale]):
    name = "locale"
    path = "/locale"
    model_class = Locale


from .language import Language  # noqa: E402
from .user import User  # noqa: E402
