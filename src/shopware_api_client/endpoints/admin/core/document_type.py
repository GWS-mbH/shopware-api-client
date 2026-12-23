from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import Owned
from shopware_api_client.endpoints.relations import ManyRelation
from shopware_api_client.models.document_type import DocumentTypeBase


class DocumentType(DocumentTypeBase, AdminModel["DocumentTypeEndpoint"]):
    documents: Annotated[ManyRelation["Document"], Owned("document_type_id")] = Field(default=...)
    document_base_configs: Annotated[ManyRelation["DocumentBaseConfig"], Owned("document_type_id")] = Field(default=...)
    document_base_config_sales_channels: Annotated[
        ManyRelation["DocumentBaseConfigSalesChannel"], Owned("document_type_id")
    ] = Field(default=...)


class DocumentTypeEndpoint(AdminEndpoint[DocumentType]):
    name = "document_type"
    path = "/document-type"
    model_class = DocumentType


from .document import Document  # noqa: E402
from .document_base_config import DocumentBaseConfig  # noqa: E402
from .document_base_config_sales_channel import DocumentBaseConfigSalesChannel  # noqa: E402
