import importlib
import pkgutil
from typing import Annotated, get_args

import pytest
from pydantic.fields import FieldInfo
from pytest_mock import MockerFixture

from shopware_api_client.base import AdminEndpoint, AdminModel
from shopware_api_client.client import AdminClient
from shopware_api_client.config import AdminConfig
from shopware_api_client.endpoints import admin
from shopware_api_client.endpoints.admin.core.currency import CurrencyEndpoint
from shopware_api_client.endpoints.admin.core.media import MediaEndpoint
from shopware_api_client.endpoints.admin.core.media_thumbnail import MediaThumbnail
from shopware_api_client.endpoints.admin.core.media_thumbnail_size import MediaThumbnailSizeEndpoint
from shopware_api_client.endpoints.admin.core.product import Product, ProductEndpoint
from shopware_api_client.endpoints.admin.core.product_configurator_setting import ProductConfiguratorSetting
from shopware_api_client.endpoints.admin.core.product_manufacturer import ProductManufacturerEndpoint
from shopware_api_client.endpoints.admin.core.product_price import ProductPrice
from shopware_api_client.endpoints.admin.core.product_visibility import ProductVisibility
from shopware_api_client.endpoints.admin.core.property_group_option import (
    PropertyGroupOption,
    PropertyGroupOptionEndpoint,
)
from shopware_api_client.endpoints.admin.core.rule import RuleEndpoint
from shopware_api_client.endpoints.admin.core.sales_channel import SalesChannelEndpoint
from shopware_api_client.endpoints.admin.core.tax import TaxEndpoint
from shopware_api_client.endpoints.base_fields import IdField, Owned, RefersTo
from shopware_api_client.structs.price import Price

PRODUCT_ID = "1" * 32
PRODUCT_VERSION_ID = "2" * 32
RULE_ID = "3" * 32
CURRENCY_ID = "4" * 32
LIST_PRICE_CURRENCY_ID = "5" * 32
MEDIA_ID = "6" * 32
UNKNOWN_ID = "7" * 32
TAX_ID = "8" * 32
MANUFACTURER_ID = "9" * 32
SALES_CHANNEL_ID = "a" * 32
OPTION_ID = "b" * 32
VARIANT_ID = "c" * 32
VARIANT_MANUFACTURER_ID = "d" * 32
VARIANT_OPTION_ID = "e" * 32


class TestForeignKeys:
    def test__get_foreign_key_fields(self) -> None:
        result = ProductPrice.get_foreign_key_fields()

        assert "product_version_id" not in result, "version_ids are not FK and should not be included"
        assert result == {
            "product_id": ProductEndpoint,
            "rule_id": RuleEndpoint,
            "price.currency_id": CurrencyEndpoint,
            "product": ProductEndpoint,
            "rule": RuleEndpoint,
        }

    def test__get_fk_ids_by_endpoint(self) -> None:
        product_price = ProductPrice(
            product_id=PRODUCT_ID,
            product_version_id=PRODUCT_VERSION_ID,
            rule_id=RULE_ID,
            quantity_start=1,
            price=[
                Price(
                    currency_id=CURRENCY_ID,
                    gross=10.0,
                    net=8.4,
                    linked=False,
                    list_price=Price(currency_id=LIST_PRICE_CURRENCY_ID, gross=12.0, net=10.1, linked=False),
                )
            ],
        )

        assert product_price.get_fk_ids_by_endpoint() == {
            ProductEndpoint: {PRODUCT_ID},
            RuleEndpoint: {RULE_ID},
            CurrencyEndpoint: {CURRENCY_ID, LIST_PRICE_CURRENCY_ID},
        }

    def test__get_fk_ids_by_endpoint_with_unset_id_field(self) -> None:
        media_thumbnail = MediaThumbnail(media_id=MEDIA_ID)

        result = media_thumbnail.get_fk_ids_by_endpoint()

        assert MediaThumbnailSizeEndpoint not in result, "endpoints of unset id fields should not be included"
        assert result == {MediaEndpoint: {MEDIA_ID}}

    def test__get_foreign_key_fields_excludes_owned_relations(self) -> None:
        result = Product.get_foreign_key_fields()

        assert "configurator_settings" not in result, "items of owned relations are created with the product"
        assert result["options"] == PropertyGroupOptionEndpoint, "many-to-many relations refer to existing entities"

    def test__get_foreign_key_fields_detects_new_fields(self, monkeypatch: pytest.MonkeyPatch) -> None:
        assert "extra_id" not in MediaThumbnail.get_foreign_key_fields()

        # pydantic replaces the fields when it collects them again, e.g. after resolving ForwardRefs
        fields = {
            **MediaThumbnail.__pydantic_fields__,
            "extra_id": FieldInfo.from_annotation(Annotated[IdField | None, RefersTo("product")]),
        }
        monkeypatch.setattr(MediaThumbnail, "__pydantic_fields__", fields)

        assert MediaThumbnail.get_foreign_key_fields()["extra_id"] == ProductEndpoint

    def test__get_foreign_key_fields_of_subclass(self) -> None:
        class ExtendedMediaThumbnail(MediaThumbnail):
            extra_id: Annotated[IdField | None, RefersTo("product")] = None

        assert "extra_id" not in MediaThumbnail.get_foreign_key_fields()
        assert ExtendedMediaThumbnail.get_foreign_key_fields()["extra_id"] == ProductEndpoint

    def test__get_foreign_key_fields_with_later_registered_endpoint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        class CustomReferenceModel(MediaThumbnail):
            custom_id: Annotated[IdField | None, RefersTo("ce_later_registered")] = None

        assert "custom_id" not in CustomReferenceModel.get_foreign_key_fields()

        monkeypatch.setitem(AdminEndpoint.registry, "ce_later_registered", MediaEndpoint)

        assert CustomReferenceModel.get_foreign_key_fields()["custom_id"] == MediaEndpoint

    def test__get_foreign_key_values_of_owned_relations(self) -> None:
        product = Product(
            id=PRODUCT_ID,
            product_number="parent",
            tax_id=TAX_ID,
            price=[Price(currency_id=CURRENCY_ID, gross=10.0, net=8.4, linked=False)],
            configurator_settings=[ProductConfiguratorSetting(product_id=PRODUCT_ID, option_id=OPTION_ID)],
            visibilities=[ProductVisibility(product_id=PRODUCT_ID, sales_channel_id=SALES_CHANNEL_ID, visibility=30)],
            children=[
                Product(
                    id=VARIANT_ID,
                    product_number="variant",
                    parent_id=PRODUCT_ID,
                    canonical_product_id=PRODUCT_ID,
                    manufacturer_id=VARIANT_MANUFACTURER_ID,
                    options=[PropertyGroupOption(id=VARIANT_OPTION_ID)],
                )
            ],
        )

        assert product.get_foreign_key_values() == {
            "tax_id": (TaxEndpoint, {TAX_ID}),
            "price.currency_id": (CurrencyEndpoint, {CURRENCY_ID}),
            "configurator_settings.option_id": (PropertyGroupOptionEndpoint, {OPTION_ID}),
            "visibilities.sales_channel_id": (SalesChannelEndpoint, {SALES_CHANNEL_ID}),
            "children.manufacturer_id": (ProductManufacturerEndpoint, {VARIANT_MANUFACTURER_ID}),
            "children.options": (PropertyGroupOptionEndpoint, {VARIANT_OPTION_ID}),
        }
        assert product.get_fk_ids_by_endpoint() == {
            TaxEndpoint: {TAX_ID},
            CurrencyEndpoint: {CURRENCY_ID},
            PropertyGroupOptionEndpoint: {OPTION_ID, VARIANT_OPTION_ID},
            SalesChannelEndpoint: {SALES_CHANNEL_ID},
            ProductManufacturerEndpoint: {VARIANT_MANUFACTURER_ID},
        }

    def test__owned_parent_fields_exist(self) -> None:
        for module in pkgutil.walk_packages(admin.__path__, f"{admin.__name__}."):
            importlib.import_module(module.name)

        models = [endpoint.model_class for endpoint in AdminEndpoint.registry.values()]
        owned_count = 0

        for model in models:
            model.model_rebuild()

            for name, info in model.model_fields.items():
                for owned in (meta for meta in info.metadata if isinstance(meta, Owned)):
                    owned_count += 1
                    related_model = get_args(info.annotation)[0]

                    assert issubclass(related_model, AdminModel), f"{model.__name__}.{name}"
                    assert owned.parent_field in related_model.model_fields, f"{model.__name__}.{name}"

        assert owned_count > 0

    async def test__get_fk_ids_by_endpoint_custom_entity(self, mocker: MockerFixture) -> None:
        client = AdminClient(config=AdminConfig(url="https://localhost", client_id="ID", client_secret="SECRET"))
        custom_entity = client.custom_entity.model_class(
            name="my_fk_custom_entity",
            fields=[
                {"name": "media", "type": "many-to-one", "reference": "media", "required": True},
                {"name": "unknown", "type": "many-to-one", "reference": "not_an_entity", "required": True},
            ],
        )

        async def fake_iter():
            yield custom_entity

        mocker.patch.object(type(client.custom_entity), "iter", return_value=fake_iter())
        await client.load_custom_entities()

        custom_model = client.my_fk_custom_entity.model_class(media_id=MEDIA_ID, unknown_id=UNKNOWN_ID)

        result = custom_model.get_fk_ids_by_endpoint()

        assert not any(UNKNOWN_ID in ids for ids in result.values()), "entities without an endpoint should not be included"
        assert result == {MediaEndpoint: {MEDIA_ID}}
