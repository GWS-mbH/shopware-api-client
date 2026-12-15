from shopware_api_client.endpoints.admin import CustomEntity

ENTITY_ID = "1" * 32
APP_ID = "2" * 32


def _response(**kwargs: object) -> dict[str, object]:
    return {
        "id": ENTITY_ID,
        "name": "custom_entity_tm_team_member",
        "fields": [],
        "appId": APP_ID,
        **kwargs,
    }


class TestCustomEntityFlags:
    def test_parses_flags_as_object(self) -> None:
        flags = {
            "admin-ui": {
                "entity": "custom_entity_tm_team_member",
                "icon": "regular-users",
                "color": "#ff68b4",
                "position": 50,
                "navigationParent": "sw-content",
            }
        }

        entity = CustomEntity(**_response(flags=flags))  # type: ignore[arg-type]

        assert entity.flags == flags

    def test_parses_flags_as_empty_list(self) -> None:
        entity = CustomEntity(**_response(flags=[]))  # type: ignore[arg-type]

        assert entity.flags == []

    def test_flags_are_optional(self) -> None:
        entity = CustomEntity(**_response())  # type: ignore[arg-type]

        assert entity.flags is None
