import asyncio
import json
import weakref
from datetime import UTC, datetime, timezone
from email.utils import parsedate_to_datetime
from functools import cached_property
from hashlib import sha256
from math import ceil
from time import time
from typing import (
    Any,
    AsyncGenerator,
    Callable,
    ClassVar,
    Generic,
    Literal,
    Self,
    Type,
    TypeVar,
    get_args,
    get_origin,
    overload,
)

from httpx2 import AsyncClient, Headers, Request, RequestError, Response, Timeout
from httpx2._types import TimeoutTypes
from pydantic import (
    AliasChoices,
    AliasGenerator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PydanticUserError,
    ValidationError,
    model_serializer,
)
from pydantic.alias_generators import to_camel
from pydantic.fields import FieldInfo
from pydantic.main import IncEx

from .cache import CacheProtocol, DictCache
from .endpoints.base_fields import IdField, Owned, PhpAssocArray, RefersTo
from .exceptions import (
    SWAPIDataValidationError,
    SWAPIError,
    SWAPIErrorList,
    SWAPIException,
    SWAPIGatewayTimeout,
    SWAPIInternalServerError,
    SWAPIServiceUnavailable,
    SWAPISqlDuplicateEntryError,
    SWAPISqlForeignKeyError,
    SWFilterException,
    SWNoClientProvided,
)
from .fieldsets import FieldSetBase
from .logging import logger

APPLICATION_JSON = "application/json"

EndpointClass = TypeVar("EndpointClass", bound="EndpointBase")
AdminEndpointClass = TypeVar("AdminEndpointClass", bound="AdminEndpoint")
ModelClass = TypeVar("ModelClass", bound="ApiModelBase")
AdminModelClass = TypeVar("AdminModelClass", bound="AdminModel")
FieldSet = TypeVar("FieldSet", bound="FieldSetBase")

_FOREIGN_KEY_SCHEMA_CACHE: weakref.WeakKeyDictionary[
    type, tuple[dict[str, FieldInfo], dict[str, str], dict[str, Owned]]
] = weakref.WeakKeyDictionary()

RETRY_CACHE_KEY = "shopware-api-client:retry:{url}:{method}"
HEADER_X_RATE_LIMIT_LIMIT = "X-Rate-Limit-Limit"
HEADER_X_RATE_LIMIT_REMAINING = "X-Rate-Limit-Remaining"
HEADER_X_RATE_LIMIT_RESET = "X-Rate-Limit-Reset"


class ConfigBase:
    def __init__(
        self,
        url: str,
        retry_after_threshold: int = 60,
        cache: CacheProtocol | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self.retry_after_threshold = retry_after_threshold
        self.cache = cache or DictCache(cleanup_cycle_seconds=10)


class ClientBase:
    api_url: str
    language_id: IdField | None = None

    def __init__(self, config: ConfigBase, *args: Any, **kwargs: Any) -> None:
        self.api_url = config.url
        self.retry_after_threshold = config.retry_after_threshold
        self.cache = config.cache

        super().__init__(*args, *kwargs)

    def __getattribute__(self, name: str) -> Any:
        value = super().__getattribute__(name)

        if isinstance(value, EndpointBase):
            # client should always return a fresh endpoint
            return value.__class__(client=self)
        return value

    async def __aenter__(self) -> "Self":
        client = self.http_client
        assert isinstance(client, AsyncClient), "http_client must be an instance of AsyncClient"
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.http_client.aclose()

    async def log_request(self, request: Request) -> None:
        if not hasattr(request, "_content"):
            await request.aread()
        logger.debug("Request: %s %s - %r <headers: %s>", request.method, request.url, request.content, request.headers)

    async def log_response(self, response: Response) -> None:
        await response.aread()
        logger.debug(
            "Response: %s - %s - %r <headers: %s>",
            response.status_code,
            response.reason_phrase,
            response.content,
            response.headers,
        )

    @cached_property
    def http_client(self) -> AsyncClient:
        return self._get_http_client()

    def _get_http_client(self) -> AsyncClient:
        raise NotImplementedError()

    def _get_headers(self) -> dict[str, str]:
        headers = {"Content-Type": APPLICATION_JSON, "Accept": APPLICATION_JSON}

        if self.language_id is not None:
            headers["sw-language-id"] = str(self.language_id)

        return headers

    @property
    def timeout(self) -> Timeout:
        client = self.http_client
        return client.timeout

    @timeout.setter
    def timeout(self, timeout: TimeoutTypes) -> None:
        client = self.http_client
        client.timeout = timeout

    def get_header_ts(self, header: str | None, fallback_time: float) -> float:
        if header is None:
            return fallback_time

        server_dt = parsedate_to_datetime(header)
        # ensure timezone-aware UTC
        if server_dt.tzinfo is None:
            server_dt = server_dt.replace(tzinfo=timezone.utc)

        return server_dt.timestamp()

    def parse_reset_time(self, headers: Headers) -> int:
        """Determine reset wait time based on server time"""
        server_ts = self.get_header_ts(headers.get("Date"), time())
        reset_ts = float(headers.get(HEADER_X_RATE_LIMIT_RESET, "0"))
        adjusted_time = reset_ts - server_ts

        return max(0, ceil(adjusted_time))

    def parse_retry_after(self, headers: Headers) -> int:
        retry_header: str | None = headers.get("Retry-After")
        if retry_header is None:
            return 1

        if retry_header.isdigit():
            return max(1, int(retry_header))

        current_time = time()
        server_ts = self.get_header_ts(headers.get("Date"), current_time)
        retry_ts = self.get_header_ts(retry_header, current_time)
        adjusted_time = retry_ts - server_ts

        return max(1, ceil(adjusted_time))

    def _serialize_response(self, response: Response) -> str:
        headers = {
            header: value
            for header, value in response.headers.items()
            if header.lower() in ("content-type", "content-length", "date", "server", "transfer-encoding")
        }

        return json.dumps(
            {
                "status_code": response.status_code,
                "content": response.content.decode(),
                "headers": headers,
            }
        )

    def _deserialize_response(self, cached_response: str) -> Response:
        data = json.loads(cached_response)
        response = Response(
            status_code=data["status_code"],
            content=data["content"].encode(),
            headers=Headers(headers=data["headers"]),
        )
        return response

    async def _make_request(self, method: str, relative_url: str, **kwargs: Any) -> Response:
        if relative_url.startswith(("http://", "https://")):
            url = relative_url
        else:
            url = f"{self.api_url}{relative_url}"
        client = self.http_client

        headers = self._get_headers()
        headers.update(kwargs.pop("headers", {}))
        kwargs.setdefault("follow_redirects", True)

        cache_for: int | None = kwargs.pop("cache_for", None)

        orig_objs: list[ApiModelBase] | list[dict[str, Any]] = kwargs.pop("orig_objs", [])
        model_class: type[AdminModel] | None = kwargs.pop("model_class", None)

        retries = int(kwargs.pop("retries", 3))
        retry_wait_base = int(kwargs.pop("retry_wait_base", 2))
        no_retry_errors = tuple(kwargs.pop("no_retry_errors", [SWAPISqlDuplicateEntryError, SWAPISqlForeignKeyError]))
        retry_errors = tuple(
            kwargs.pop("retry_errors", [SWAPIInternalServerError, SWAPIServiceUnavailable, SWAPIGatewayTimeout])
        )

        if cache_for:
            kwargs_hash = sha256(json.dumps(kwargs, sort_keys=True, default=str).encode()).hexdigest()
            headers_hash = sha256(json.dumps(headers, sort_keys=True, default=str).encode()).hexdigest()
            cache_key = f"shopware_api_client:cached_request:{method}:{url}:{kwargs_hash}:{headers_hash}"
            cached_response = await self.cache.get(cache_key)
            if cached_response:
                logger.debug(f"Cache hit for {method} {url} with kwargs {kwargs} and headers {headers}")
                return self._deserialize_response(cached_response)

        for attempt in range(retries + 1):
            try:
                response = await client.request(method, url, headers=headers, extensions={"model_class": model_class}, **kwargs)
            except RequestError as exc:
                if attempt >= retries:
                    raise SWAPIException(f"HTTP client exception ({exc.__class__.__name__}). Details: {str(exc)}")
                continue

            if response.status_code == 429:
                if attempt >= retries:
                    raise SWAPIError.from_response(response, orig_objs)

                # Retry after
                await asyncio.sleep(self.parse_retry_after(response.headers))
                continue

            if response.status_code >= 400:
                # retry other failure codes
                try:
                    errors: list = response.json().get("errors")
                    # ensure `errors` attribute is a list/tuple, fallback to from_response if not
                    if not isinstance(errors, (list, tuple)):
                        raise ValueError("`errors` attribute in json not a list/tuple!")

                    error = SWAPIError.from_errors(errors, response, orig_objs)
                except ValueError:
                    error = SWAPIError.from_response(response, orig_objs)

                if isinstance(error, SWAPIErrorList) and len(error.errors) == 1:
                    error = error.errors[0]

                if isinstance(error, SWAPIErrorList):
                    if any(isinstance(err, no_retry_errors) for err in error.errors):
                        raise error

                    if not any(isinstance(err, retry_errors) for err in error.errors):
                        raise error

                elif isinstance(error, no_retry_errors) or not isinstance(error, retry_errors):
                    raise error

                if attempt >= retries:
                    raise error

                await asyncio.sleep(retry_wait_base * (2**attempt))
                continue

            if response.status_code == 200 and response.headers.get("Content-Type", "").startswith(APPLICATION_JSON):
                # guard against "200 okay" responses with malformed json
                try:
                    setattr(response, "json_cached", response.json())
                    break
                except json.JSONDecodeError:
                    # retries exhausted?
                    if attempt >= retries:
                        response.status_code = 500
                        exception = SWAPIError.from_response(response, orig_objs)
                        # prefix details with x-trace-header to
                        exception.detail = (
                            f"x-trace-id: {str(response.headers.get('x-trace-id', 'not-set'))}" + exception.detail
                        )
                        raise exception

        if cache_for:
            await self.cache.set(cache_key, self._serialize_response(response), cache_for)

        return response

    async def get(self, relative_url: str, **kwargs: Any) -> Response:
        return await self._make_request(method="GET", relative_url=relative_url, **kwargs)

    async def post(self, relative_url: str, **kwargs: Any) -> Response:
        # we need to set a response type, otherwise we don't get one
        relative_url += "?_response=basic" if "?" not in relative_url else "&_response=basic"
        return await self._make_request(method="POST", relative_url=relative_url, **kwargs)

    async def patch(self, relative_url: str, **kwargs: Any) -> Response:
        # we need to set a reponse type, otherwise we don't get one
        relative_url += "?_response=basic" if "?" not in relative_url else "&_response=basic"
        return await self._make_request(method="PATCH", relative_url=relative_url, **kwargs)

    async def delete(self, relative_url: str, **kwargs: Any) -> Response:
        return await self._make_request(method="DELETE", relative_url=relative_url, **kwargs)

    async def upload(self, relative_url: str, **kwargs: Any) -> Response:
        return await self._make_request(
            method="POST", relative_url=relative_url, headers={"Content-Type": "application/octet-stream"}, **kwargs
        )

    async def close(self) -> None:
        await self.http_client.aclose()

    async def bulk_upsert(
        self,
        name: str,
        objs: list[ModelClass] | list[dict[str, Any]],
        **request_kwargs: Any,
    ) -> dict[str, Any]:
        raise SWAPIException("bulk_upsert is only supported in the admin API")

    async def bulk_delete(
        self,
        name: str,
        objs: list[ModelClass] | list[dict[str, Any]],
        **request_kwargs: Any,
    ) -> dict[str, Any]:
        raise SWAPIException("bulk_delete is only supported in the admin API")

    def set_language(self, language_id: "IdField | None") -> None:
        self.language_id = language_id


class EndpointMixin(Generic[EndpointClass]):
    def __init__(self, client: ClientBase | None = None, **kwargs: dict[str, Any]) -> None:
        self._client: ClientBase | None = client
        super().__init__(**kwargs)

    @classmethod
    def using(cls, client: ClientBase) -> EndpointClass:
        # we want a fresh endpoint
        endpoint: EndpointClass = getattr(client, cls._identifier.get_default()).__class__(client)  # type: ignore
        return endpoint

    def _get_client(self) -> ClientBase:
        if self._client is None:
            raise SWNoClientProvided("Model has no api client set. Use `using` to set a client.")
        return self._client

    def _get_endpoint(self) -> EndpointClass:
        # we want a fresh endpoint
        client = self._get_client()
        endpoint: EndpointClass = getattr(client, self._identifier).__class__(client)  # type: ignore
        return endpoint


class ApiModelBaseFields(BaseModel):
    id: "IdField | None" = None
    version_id: IdField | None = None
    translated: PhpAssocArray | None = None
    created_at: AwareDatetime | None = Field(default_factory=lambda: datetime.now(UTC), exclude=True)
    updated_at: AwareDatetime | None = Field(default=None, exclude=True)
    extensions: PhpAssocArray | None = Field(default=None, exclude=True)

    def ensure_id(self) -> "IdField":
        if self.id is None:
            raise ValueError("Required obj to have an ID, but ID was None.")
        return self.id


class ApiModelBase(ApiModelBaseFields):
    model_config = ConfigDict(
        alias_generator=AliasGenerator(
            validation_alias=lambda field_name: AliasChoices(field_name, to_camel(field_name)),
            serialization_alias=lambda field_name: to_camel(field_name),
        ),
        validate_assignment=True,
    )

    def __init__(self, client: ClientBase | None = None, **kwargs: dict[str, Any]) -> None:
        self._insert_translations(data=kwargs, translations=kwargs.get("translated"))

        try:
            BaseModel.__init__(self, **kwargs)
        except PydanticUserError:
            self.model_rebuild()
            BaseModel.__init__(self, **kwargs)

        # Pydantic doesn't do a good job at calling the parents, so we have to help
        if isinstance(self, EndpointMixin):
            EndpointMixin.__init__(self, client=client)

    def __setattr__(self, name: str, value: Any) -> Any:
        from .endpoints.relations import ForeignRelation, ManyRelation

        fields = super().__getattribute__("model_fields")

        if name in fields and get_origin(fields[name].annotation) in [ForeignRelation, ManyRelation]:
            field = super().__getattribute__(name)
            return field.__set__(self, value)

        return super().__setattr__(name, value)

    def __getattribute__(self, name: str) -> Any:
        from .endpoints.relations import ForeignRelation, ManyRelation

        if name.startswith("__pydantic"):
            return super().__getattribute__(name)

        fields = super().__getattribute__("model_fields")

        # hack to get the actual ForeignKey-Instance
        if name.endswith("__raw") and name[:-5] in fields:
            return super().__getattribute__(name[:-5])

        if name in fields and get_origin(fields[name].annotation) in [ForeignRelation, ManyRelation]:
            field = super().__getattribute__(name)
            return field.__get__(self, type(self))

        return super().__getattribute__(name)

    @staticmethod
    def _insert_translations(data: dict[str, Any], translations: dict[str, Any] | list[Any] | None) -> dict[str, Any]:
        if not isinstance(translations, dict):
            return data

        for key, value in translations.items():
            if value and data.get(key) is None:
                data[key] = value

        return data

    @model_serializer(mode="wrap")
    def ser_model(self, serializer: Callable[..., dict[str, Any]]) -> dict[str, Any]:
        from .endpoints.relations import ForeignRelation, ManyRelation

        ser_dict = serializer(self)

        # If we don't ask the api for related fields it returns "null" for this field
        # But the API also doesn't like if we send null back, so we need to remove them here
        for field, info in self.model_fields.items():
            if get_origin(info.annotation) in [ForeignRelation, ManyRelation]:
                raw_obj = getattr(self, f"{field}__raw")
                if raw_obj.data is None and not raw_obj.changed:
                    ser_dict.pop(field, None)

                    if info.serialization_alias is not None:
                        ser_dict.pop(info.serialization_alias, None)

        return ser_dict


class AdminModel(ApiModelBase, EndpointMixin[AdminEndpointClass], Generic[AdminEndpointClass]):
    def __init__(self, client: ClientBase | None = None, **kwargs: dict[str, Any]) -> None:
        super().__init__(client, **kwargs)

    async def save(
        self, force_insert: bool = False, update_fields: IncEx | None = None
    ) -> "AdminModel[Any] | dict | None":
        endpoint = self._get_endpoint()

        if force_insert or self.id is None:
            result = await endpoint.create(obj=self)
        else:
            result = await endpoint.update(pk=self.id, obj=self, update_fields=update_fields)

        return result

    async def delete(self) -> bool:
        endpoint = self._get_endpoint()

        # without id we can't delete
        if self.id is None:
            return False

        return await endpoint.delete(pk=self.id)

    @classmethod
    def _get_foreign_key_schema(cls) -> tuple[dict[str, str], dict[str, Owned]]:  # noqa: S3776
        """
        Returns the entity names of the foreign key fields and the owned relations of this model.
        Both only depend on the model class, so they are cached per class.
        """
        from .endpoints import admin  # noqa: F401 | Ensure all models are loaded to resolve the ForwardRefs
        from .endpoints.relations import ForeignRelation, ManyRelation

        # relations use ForwardRefs, so the model may be incomplete and the related model unresolved
        if not cls.__pydantic_complete__:
            cls.model_rebuild()

        model_fields = cls.__pydantic_fields__
        cached = _FOREIGN_KEY_SCHEMA_CACHE.get(cls)

        # pydantic replaces the fields when it collects them again, which makes a cached result stale
        if cached is not None and cached[0] is model_fields:
            return cached[1], cached[2]

        fields: dict[str, str] = {}
        owned_fields: dict[str, Owned] = {}

        for name, info in model_fields.items():
            # items of owned relations are created together with this model, their references are checked instead
            if owned := next((meta for meta in info.metadata if isinstance(meta, Owned)), None):
                owned_fields[name] = owned
                continue

            entity_name = next((meta.entity for meta in info.metadata if isinstance(meta, RefersTo)), None)

            if entity_name is None and get_origin(info.annotation) in [ForeignRelation, ManyRelation]:
                related_model: type[AdminModel[Any]] = get_args(info.annotation)[0]
                entity_name = related_model._identifier.get_default()  # type: ignore

            if entity_name is not None:
                fields[name] = entity_name
                continue

            # id fields can also live on a fieldset, e.g. `Price.currency_id`
            annotations: list[tuple[str, Any, frozenset[type]]] = [
                (name, annotation, frozenset()) for annotation in get_args(info.annotation)
            ]

            while annotations:
                prefix, annotation, seen = annotations.pop(0)

                if not isinstance(annotation, type) or not issubclass(annotation, FieldSetBase):
                    annotations.extend((prefix, nested, seen) for nested in get_args(annotation))
                    continue

                if annotation in seen:
                    continue

                for nested_name, nested in annotation.model_fields.items():
                    entity_name = next((meta.entity for meta in nested.metadata if isinstance(meta, RefersTo)), None)

                    if entity_name is not None:
                        fields[f"{prefix}.{nested_name}"] = entity_name
                        continue

                    annotations.extend(
                        (f"{prefix}.{nested_name}", nested_annotation, seen | {annotation})
                        for nested_annotation in get_args(nested.annotation)
                    )

        # only complete models are cached, otherwise related models may be missing in the result
        if cls.__pydantic_complete__:
            _FOREIGN_KEY_SCHEMA_CACHE[cls] = model_fields, fields, owned_fields

        return fields, owned_fields

    @classmethod
    def get_foreign_key_fields(cls) -> dict[str, Type["AdminEndpoint[Any]"]]:
        fields, _ = cls._get_foreign_key_schema()
        endpoints: dict[str, Type[AdminEndpoint[Any]]] = {}

        for field_name, entity_name in fields.items():
            # entities without an endpoint can't be checked, so they are left out
            if (endpoint_class := AdminEndpoint.registry.get(entity_name)) is not None:
                endpoints[field_name] = endpoint_class

        return endpoints

    def get_foreign_key_values(self) -> dict[str, tuple[Type["AdminEndpoint[Any]"], set[IdField]]]:  # noqa: S3776
        """
        Returns the referenced ids per foreign key field.
        References of items in owned relations are included with the relation name as prefix,
        e.g. `configurator_settings.option_id`.
        """
        from .endpoints.relations import ForeignRelation, ManyRelation

        result: dict[str, tuple[Type[AdminEndpoint[Any]], set[IdField]]] = {}

        for field_name, endpoint_class in self.get_foreign_key_fields().items():
            name, _, nested_name = field_name.partition(".")
            ids: set[IdField] = set()

            if nested_name:
                # fieldsets can nest themselves, e.g. `Price.list_price`, so all values of the leaf field are collected
                leaf_name = nested_name.rsplit(".", 1)[-1]
                stack: list[Any] = [getattr(self, name)]
                seen: set[int] = set()

                while stack:
                    value = stack.pop()

                    if isinstance(value, list):
                        stack.extend(value)
                    elif isinstance(value, FieldSetBase) and id(value) not in seen:
                        seen.add(id(value))

                        for nested_field in type(value).model_fields:
                            nested_value = getattr(value, nested_field)

                            if nested_field != leaf_name:
                                stack.append(nested_value)
                            elif nested_value is not None:
                                ids.add(nested_value)

            elif get_origin(type(self).model_fields[name].annotation) in [ForeignRelation, ManyRelation]:
                data = getattr(self, f"{name}__raw").data
                ids = {obj.id for obj in (data if isinstance(data, list) else [data]) if obj and obj.id is not None}

            elif (value := getattr(self, name)) is not None:
                ids = {value}

            if ids:
                result[field_name] = endpoint_class, ids

        _, owned_fields = type(self)._get_foreign_key_schema()

        for name, owned in owned_fields.items():
            for item in getattr(self, f"{name}__raw").data or []:
                for field_name, (endpoint_class, ids) in item.get_foreign_key_values().items():
                    # the reference back to this object is set by the relation itself
                    if field_name.partition(".")[0] == owned.parent_field:
                        continue

                    # items can also refer to this object in other fields, e.g. `canonical_product_id` of variants
                    if isinstance(self, endpoint_class.model_class):
                        ids = ids - {self.id}

                    if ids:
                        _, existing_ids = result.setdefault(f"{name}.{field_name}", (endpoint_class, set()))
                        existing_ids.update(ids)

        return result

    def get_fk_ids_by_endpoint(self) -> dict[Type["AdminEndpoint[Any]"], set[IdField]]:
        result: dict[Type[AdminEndpoint[Any]], set[IdField]] = {}

        for endpoint_class, ids in self.get_foreign_key_values().values():
            result.setdefault(endpoint_class, set()).update(ids)

        return result


class CustomFieldsMixin(BaseModel):
    custom_fields: PhpAssocArray | None = None


class EndpointBase:
    name: str
    path: str
    search_prefix: str = "/search"

    def __init__(self, client: ClientBase, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.client = client

    def _parse_data(self, response_dict: dict[str, Any]) -> list[dict[str, Any]]:
        if "data" in response_dict:
            key = "data"
        elif "elements" in response_dict:
            key = "elements"
        else:
            key = None

        data: list[dict[str, Any]] | dict[str, Any] = response_dict[key] if key else response_dict

        if isinstance(data, dict):
            return [data]

        return data

    def _parse_data_single(self, reponse_dict: dict[str, Any]) -> dict[str, Any]:
        return self._parse_data(reponse_dict)[0]


class EndpointSearchMixin(Generic[ModelClass]):
    model_class: Type[ModelClass]

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)

        self._filter: list[dict[str, Any]] = []
        self._limit: int | None = None
        self._page: int | None = None
        self._sort: list[dict[str, Any]] = []
        self._associations: dict[str, dict[str, Any]] = {}
        self._includes: dict[str, list[str]] = {}

    def _is_search_query(self) -> bool:
        return any([self._filter, self._sort, self._associations, self._includes])

    def _get_data_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}

        if self._filter:
            data["filter"] = self._filter

        if self._sort:
            data["sort"] = self._sort

        if self._limit is not None:
            data["limit"] = self._limit

        if self._page is not None:
            data["page"] = self._page

        if self._associations:
            data["associations"] = self._associations

        if self._includes:
            data["includes"] = self._includes

        return data

    def _serialize_field_name(self, name: str) -> str:
        from .endpoints.relations import ForeignRelation, ManyRelation

        # if a model contains ForwardRefs it may be not complete and missing some aliases
        if not self.model_class.__pydantic_complete__:
            self.model_class.model_rebuild()

        if name == getattr(self.model_class, "_identifier").get_default():
            return name

        if name in self.model_class.model_fields:
            field = self.model_class.model_fields[name]
        else:
            return to_camel(name)

        if get_origin(field.annotation) in [ForeignRelation, ManyRelation]:
            return to_camel(name)
        else:
            return self.model_class.model_fields[name].serialization_alias or name

    def select_related(self, **kwargs: Any) -> Self:
        self._associations.update({self._serialize_field_name(field): data for field, data in kwargs.items()})
        return self

    def only(self, **kwargs: list[str]) -> Self:
        for field, data in kwargs.items():
            self._includes[self._serialize_field_name(field)] = [self._serialize_field_name(d) for d in data]

        return self

    @overload
    def filter(self, **kwargs: Any) -> Self: ...

    @overload
    def filter(self, _negate_filters: bool = False, **kwargs: Any) -> Self: ...

    def filter(self, _negate_filters: bool = False, **kwargs: Any) -> Self:
        negate_queries = []

        for key, value in kwargs.items():
            filter_term = ""
            filter_type = "equals"

            field_parts = key.split("__")

            if len(field_parts) > 1:
                filter_term = field_parts[-1]

                match filter_term:
                    case "in":
                        filter_type = "equalsAny"
                    case "contains":
                        filter_type = "contains"
                    case "gt":
                        filter_type = "range"
                    case "gte":
                        filter_type = "range"
                    case "lt":
                        filter_type = "range"
                    case "lte":
                        filter_type = "range"
                    case "range":
                        filter_type = "range"
                    case "startswith":
                        filter_type = "prefix"
                    case "endswith":
                        filter_type = "suffix"
                    case _:
                        filter_term = ""

            if field_parts[0] not in self.model_class.model_fields:
                raise SWFilterException(
                    f"Unknown Field: {field_parts[0]}. Available fields: {self.model_class.model_fields.keys()}"
                )

            if filter_term != "":
                field_parts = field_parts[:-1]

            if len(field_parts) >= 2:
                field = "%s.%s" % (
                    self._serialize_field_name(field_parts[0]),
                    ".".join(field_parts[1:]),
                )
            else:
                field = self._serialize_field_name(field_parts[0])

            parameters = {}

            # range has additional parameters
            if filter_type == "range":
                if filter_term == "range":
                    parameters = {"gte": value[0], "lte": value[1]}
                else:
                    parameters = {filter_term: value}

            if _negate_filters:
                negate_queries.append({"type": filter_type, "field": field, "value": value, "parameters": parameters})
            else:
                self._filter.append({"type": filter_type, "field": field, "value": value, "parameters": parameters})

        if negate_queries:
            self._filter.append({"type": "not", "operator": "and", "queries": negate_queries})

        return self

    def exclude(self, **kwargs: Any) -> Self:
        return self.filter(_negate_filters=True, **kwargs)

    def limit(self, count: int | None) -> "Self":
        self._limit = count
        return self

    def page(self, num: int | None) -> "Self":
        self._page = num
        return self

    def order_by(self, fields: str | tuple[str]) -> "Self":
        if isinstance(fields, str):
            fields = (fields,)

        for field in fields:
            if field.startswith("-"):
                field = field[1:]
                order = "DESC"
            else:
                order = "ASC"

            if field not in self.model_class.model_fields:
                raise SWFilterException(
                    f"Unknown Field: {field}. Available fields: {self.model_class.model_fields.keys()}"
                )
            else:
                field = self._serialize_field_name(field)

            self._sort.append({"field": field, "order": order})

        return self

    def get_filter_dict(self) -> dict[str, Any]:
        return self._get_data_dict()


class AdminEndpoint(EndpointBase, EndpointSearchMixin, Generic[AdminModelClass]):
    model_class: Type[AdminModelClass]
    registry: ClassVar[dict[str, Type["AdminEndpoint[Any]"]]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)

        if (model_class := getattr(cls, "model_class", None)) is not None:
            AdminEndpoint.registry[model_class._identifier.get_default()] = cls

    @overload
    def _parse_response(self, data: list[dict[str, Any]]) -> list[AdminModelClass]:
        # typing overload
        ...

    @overload
    def _parse_response(self, data: dict[str, Any]) -> AdminModelClass:
        # typing overload
        ...

    def _parse_response(self, data: list[dict[str, Any]] | dict[str, Any]) -> list[AdminModelClass] | AdminModelClass:
        single = False

        if isinstance(data, dict):
            single = True
            data = [data]

        result_list: list[AdminModelClass] = []
        errors = []

        for entry in data:
            model_class = self.model_class

            try:
                if "attributes" in entry:
                    obj = model_class(client=self.client, id=entry["id"], **entry["attributes"])
                else:
                    obj = model_class(client=self.client, **entry)
            except ValidationError as exc:
                # catch pydantic validation errors, log faulty result with tracking data and attach to errors
                # (errors will be raised after checking all result objects)
                data = dict(id=entry["id"], **entry["attributes"]) if "attributes" in entry else entry
                logger.error(
                    "Invalid Shopware data",
                    extra={"model": self.model_class, "id": data.get("id"), "data": data, "detail": str(exc)},
                )
                errors.append(exc)
                continue

            result_list.append(obj)

        if errors:
            raise SWAPIDataValidationError(errors=errors)

        if single:
            return result_list[0]

        return result_list

    @overload
    async def all(self, *, raw: Literal[False] = False, cache_for: int | None = None) -> list[AdminModelClass]: ...

    @overload
    async def all(self, *, raw: Literal[True] = True, cache_for: int | None = None) -> list[dict[str, Any]]: ...

    @overload
    async def all(self) -> list[AdminModelClass]: ...

    async def all(
        self, raw: bool = False, cache_for: int | None = None
    ) -> list[AdminModelClass] | list[dict[str, Any]]:
        data = self._get_data_dict()

        if self._is_search_query():
            result = await self.client.post(f"{self.search_prefix}{self.path}", json=data, cache_for=cache_for, model_class=self.model_class)
        else:
            result = await self.client.get(self.path, params=data, cache_for=cache_for, model_class=self.model_class)

        result_data: list[dict[str, Any]] = self._parse_data(result.json())

        if raw:
            return result_data

        return self._parse_response(result_data)

    @overload
    async def get(self, pk: str, *, raw: Literal[False] = False, cache_for: int | None = None) -> AdminModelClass: ...

    @overload
    async def get(self, pk: str, *, raw: Literal[True] = True, cache_for: int | None = None) -> dict[str, Any]: ...

    @overload
    async def get(self, pk: str) -> AdminModelClass: ...

    async def get(self, pk: str, raw: bool = False, cache_for: int | None = None) -> AdminModelClass | dict[str, Any]:
        result = await self.client.get(f"{self.path}/{pk}", cache_for=cache_for, model_class=self.model_class)
        result_data: dict[str, Any] = self._parse_data_single(result.json())

        if raw:
            return result_data

        return self._parse_response(result_data)

    @overload
    async def update(
        self, pk: str, obj: AdminModelClass | dict[str, Any], update_fields: IncEx | None, raw: Literal[False]
    ) -> AdminModelClass | None: ...

    @overload
    async def update(
        self, pk: str, obj: AdminModelClass | dict[str, Any], update_fields: IncEx | None, raw: Literal[True]
    ) -> dict[str, Any] | None: ...

    @overload
    async def update(
        self, pk: str, obj: AdminModelClass | dict[str, Any], update_fields: IncEx | None
    ) -> AdminModelClass | None: ...

    @overload
    async def update(self, pk: str, obj: AdminModelClass | dict[str, Any]) -> AdminModelClass | None: ...

    async def update(
        self, pk: str, obj: AdminModelClass | dict[str, Any], update_fields: IncEx | None = None, raw: bool = False
    ) -> AdminModelClass | dict[str, Any] | None:
        if isinstance(obj, ApiModelBase):
            data = obj.model_dump_json(by_alias=True, include=update_fields)
        else:
            data = json.dumps(obj)

        result = await self.client.patch(f"{self.path}/{pk}", data=data, orig_objs=[obj], model_class=self.model_class)
        # 204 - "no data" handling
        if result.status_code == 204:
            return None

        result_data: dict[str, Any] = self._parse_data_single(result.json())

        if raw:
            return result_data

        return self._parse_response(result_data)

    @overload
    async def first(self, *, raw: Literal[False] = False, cache_for: int | None = None) -> AdminModelClass | None: ...

    @overload
    async def first(self, *, raw: Literal[True] = True, cache_for: int | None = None) -> dict[str, Any] | None: ...

    @overload
    async def first(self) -> AdminModelClass | None: ...

    async def first(self, raw: bool = False, cache_for: int | None = None) -> AdminModelClass | dict[str, Any] | None:
        self._limit = 1
        result = await self.all(raw=raw, cache_for=cache_for)

        # return None instead of an KeyError, if result is empty
        if len(result) == 0:
            return None

        return result[0]

    @overload
    async def create(self, obj: AdminModelClass | dict[str, Any], raw: Literal[False]) -> AdminModelClass | None: ...

    @overload
    async def create(self, obj: AdminModelClass | dict[str, Any], raw: Literal[True]) -> dict[str, Any] | None: ...

    @overload
    async def create(
        self, obj: AdminModelClass | dict[str, Any], raw: bool
    ) -> AdminModelClass | dict[str, Any] | None: ...

    @overload
    async def create(self, obj: AdminModelClass | dict[str, Any]) -> AdminModelClass | None: ...

    async def create(
        self, obj: AdminModelClass | dict[str, Any], raw: bool = False
    ) -> AdminModelClass | dict[str, Any] | None:
        if isinstance(obj, ApiModelBase):
            data = obj.model_dump_json(by_alias=True)
        else:
            data = json.dumps(obj)

        result = await self.client.post(f"{self.path}", data=data, orig_objs=[obj], model_class=self.model_class)
        # 204 - "no data" handling
        if result.status_code == 204:
            return None

        result_data: dict[str, Any] = self._parse_data_single(result.json())

        if raw:
            return result_data

        return self._parse_response(result_data)

    async def delete(self, pk: str) -> bool:
        response = await self.client.delete(f"{self.path}/{pk}", model_class=self.model_class)

        return response.status_code == 204

    @overload
    async def get_related(
        self, parent: AdminModel[Any], relation: str, raw: Literal[False]
    ) -> list[AdminModelClass]: ...

    @overload
    async def get_related(self, parent: AdminModel[Any], relation: str, raw: Literal[True]) -> list[dict[str, Any]]: ...

    @overload
    async def get_related(
        self, parent: AdminModel[Any], relation: str, raw: bool
    ) -> list[AdminModelClass] | list[dict[str, Any]]: ...

    @overload
    async def get_related(self, parent: AdminModel[Any], relation: str) -> list[AdminModelClass]: ...

    async def get_related(
        self, parent: AdminModel[Any], relation: str, raw: bool = False
    ) -> list[AdminModelClass] | list[dict[str, Any]]:
        parent_endpoint = parent._get_endpoint()
        result = await self.client.get(f"{parent_endpoint.path}/{parent.id}/{relation}", model_class=self.model_class)
        result_data: list[dict[str, Any]] = self._parse_data(result.json())

        if raw:
            return result_data

        return self._parse_response(result_data)

    async def bulk_upsert(
        self, objs: list[AdminModelClass] | list[dict[str, Any]], **request_kwargs: Any
    ) -> dict[str, Any]:
        return await self.client.bulk_upsert(name=self.name, objs=objs, model_class=self.model_class, **request_kwargs)

    async def bulk_delete(
        self, objs: list[AdminModelClass] | list[dict[str, Any]], **request_kwargs: Any
    ) -> dict[str, Any]:
        return await self.client.bulk_delete(name=self.name, objs=objs, model_class=self.model_class, **request_kwargs)

    @overload
    def iter(
        self, *, batch_size: int = 100, raw: Literal[False] = False, cache_for: int | None = None
    ) -> AsyncGenerator[AdminModelClass, None]: ...

    @overload
    def iter(
        self, *, batch_size: int = 100, raw: Literal[True] = True, cache_for: int | None = None
    ) -> AsyncGenerator[dict[str, Any], None]: ...

    @overload
    def iter(self) -> AsyncGenerator[AdminModelClass, None]: ...

    async def iter(
        self, batch_size: int = 100, raw: bool = False, cache_for: int | None = None
    ) -> AsyncGenerator[AdminModelClass | dict[str, Any], None]:
        self._limit = batch_size
        data = self._get_data_dict()
        is_search_query = self._is_search_query()
        page = 1

        if is_search_query:
            url = f"/search{self.path}"
        else:
            url = self.path

        while True:
            data["page"] = page
            if is_search_query:
                result = await self.client.post(url, json=data, cache_for=cache_for, model_class=self.model_class)
            else:
                result = await self.client.get(url, params=data, cache_for=cache_for, model_class=self.model_class)

            result_dict: dict[str, Any] = result.json()
            result_data: list[dict[str, Any]] = self._parse_data(result_dict)

            for entry in result_data:
                if raw:
                    yield entry
                else:
                    yield self._parse_response(entry)

            if len(result_data) >= batch_size:
                page += 1
            else:
                break


class StoreEndpoint(EndpointBase):
    @overload
    @staticmethod
    def _parse_response(data: list[dict[str, Any]], cls: Type[ModelClass | FieldSet]) -> list[ModelClass | FieldSet]:
        # typing overload
        ...

    @overload
    @staticmethod
    def _parse_response(data: dict[str, Any], cls: Type[ModelClass | FieldSet]) -> ModelClass | FieldSet:
        # typing overload
        ...

    @staticmethod
    def _parse_response(
        data: list[dict[str, Any]] | dict[str, Any], cls: Type[ModelClass | FieldSet]
    ) -> list[ModelClass | FieldSet] | ModelClass | FieldSet:
        single = False

        if isinstance(data, dict):
            single = True
            data = [data]

        result_list: list[ModelClass | FieldSet] = []
        errors = []

        for entry in data:
            try:
                obj = cls(**entry)
            except ValidationError as exc:
                # catch pydantic validation errors, log faulty result with tracking data and attach to errors
                # (errors will be raised after checking all result objects)
                logger.error(
                    "Invalid Shopware data",
                    extra={"ModelClass": cls, "id": entry.get("id"), "data": entry, "detail": str(exc)},
                )
                errors.append(exc)
                continue

            result_list.append(obj)

        if errors:
            raise SWAPIDataValidationError(errors=errors)

        if single:
            return result_list[0]

        return result_list


class StoreSearchEndpoint(StoreEndpoint, EndpointSearchMixin, Generic[ModelClass]):
    path: str

    @overload
    async def all(self, *, raw: Literal[False] = False, cache_for: int | None = None) -> list[ModelClass]: ...

    @overload
    async def all(self, *, raw: Literal[True] = True, cache_for: int | None = None) -> list[dict[str, Any]]: ...

    @overload
    async def all(self) -> list[ModelClass] | list[dict[str, Any]]: ...

    async def all(self, raw: bool = False, cache_for: int | None = None) -> list[ModelClass] | list[dict[str, Any]]:
        data = self._get_data_dict()

        result = await self.client.post(self.path, json=data, cache_for=cache_for)

        result_data: list[dict[str, Any]] = result.json().get("elements", [])

        if raw:
            return result_data

        return self._parse_response(result_data, cls=self.model_class)

    @overload
    def iter(
        self, *, batch_size: int = 100, raw: Literal[False] = False, cache_for: int | None = None
    ) -> AsyncGenerator[ModelClass, None]: ...

    @overload
    def iter(
        self, *, batch_size: int = 100, raw: Literal[True] = True, cache_for: int | None = None
    ) -> AsyncGenerator[dict[str, Any], None]: ...

    @overload
    def iter(self) -> AsyncGenerator[ModelClass, None]: ...

    async def iter(
        self, batch_size: int = 100, raw: bool = False, cache_for: int | None = None
    ) -> AsyncGenerator[ModelClass | dict[str, Any], None]:
        self._limit = batch_size
        data = self._get_data_dict()
        page = 1

        while True:
            data["page"] = page
            result = await self.client.post(self.path, json=data, cache_for=cache_for)

            result_dict: dict[str, Any] = result.json()
            result_data: list[dict[str, Any]] = self._parse_data(result_dict)

            for entry in result_data:
                if raw:
                    yield entry
                else:
                    yield self._parse_response(entry, cls=self.model_class)

            if "next" in result_dict.get("links", {}) and len(result_data) > 0:
                page += 1
            else:
                break

    @overload
    async def first(self, *, raw: Literal[False] = False, cache_for: int | None = None) -> ModelClass | None: ...

    @overload
    async def first(self, *, raw: Literal[True] = True, cache_for: int | None = None) -> dict[str, Any] | None: ...

    @overload
    async def first(self) -> ModelClass | None: ...

    async def first(self, raw: bool = False, *, cache_for: int | None = None) -> ModelClass | dict[str, Any] | None:
        self._limit = 1
        result = await self.all(raw=raw, cache_for=cache_for)

        # return None instead of an KeyError, if result is empty
        if len(result) == 0:
            return None

        return result[0]
