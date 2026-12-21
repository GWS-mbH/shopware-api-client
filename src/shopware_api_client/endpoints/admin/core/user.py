from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ForeignRelation, ManyRelation
from shopware_api_client.models.user import UserBase


class User(UserBase, AdminModel["UserEndpoint"]):
    locale: ForeignRelation["Locale"] = Field(default=...)
    avatar_media: ManyRelation["Media"] = Field(default=...)
    media: Annotated[ManyRelation["Media"], Owned("user_id")] = Field(default=...)
    state_machine_history_entries: Annotated[ManyRelation["StateMachineHistory"], Owned("user_id")] = Field(default=...)
    created_orders: Annotated[ManyRelation["Order"], Owned("created_by_id")] = Field(default=...)
    updated_orders: Annotated[ManyRelation["Order"], Owned("updated_by_id")] = Field(default=...)
    created_customers: Annotated[ManyRelation["Customer"], Owned("created_by_id")] = Field(default=...)
    updated_customers: Annotated[ManyRelation["Customer"], Owned("updated_by_id")] = Field(default=...)
    acl_roles: ManyRelation["AclRole"] = Field(default=...)

    """
    Todo:
    access_keys[UserAccessKey], configs[UserConfig], import_export_log_entries[ImportExportLog],
    recovery_user[UserRecovery]
    """


class UserEndpoint(AdminEndpoint[User]):
    name = "user"
    path = "/user"
    model_class = User


from .acl_role import AclRole  # noqa: E402
from .customer import Customer  # noqa: E402
from .locale import Locale  # noqa: E402
from .media import Media  # noqa: E402
from .order import Order  # noqa: E402
from .state_machine_history import StateMachineHistory  # noqa: E402
