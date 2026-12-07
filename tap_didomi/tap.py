"""Didomi tap class."""

from __future__ import annotations

import time
from functools import cached_property

import requests
from singer_sdk import RESTStream, Tap
from singer_sdk import typing as th
from singer_sdk.authenticators import APIAuthenticatorBase
from singer_sdk.pagination import (
    BaseAPIPaginator,
    JSONPathPaginator,
    OffsetPaginator,
)

TOKEN_TTL_SECONDS = 50 * 60


class DidomiAuthenticator(APIAuthenticatorBase):
    """Exchanges key + secret for a bearer token, refreshed before its 1h expiry."""

    def __init__(self, url_base: str, key: str, secret: str) -> None:  # noqa: D107
        super().__init__()
        self._url = f"{url_base}/sessions"
        self._body = {"type": "api-key", "key": key, "secret": secret}
        self._expires_at = 0.0

    def authenticate_request(self, request):  # noqa: ANN001, ANN201, D102
        if time.time() >= self._expires_at:
            response = requests.post(self._url, json=self._body, timeout=30)
            response.raise_for_status()
            self.auth_headers = {
                "Authorization": f"Bearer {response.json()['access_token']}"
            }
            self._expires_at = time.time() + TOKEN_TTL_SECONDS
        return super().authenticate_request(request)


class TotalOffsetPaginator(OffsetPaginator):
    """`$skip` offsets until `skip + limit` reaches the envelope's `total`."""

    def has_more(self, response):  # noqa: ANN001, ANN201, D102
        body = response.json()
        return bool(body["data"]) and body["skip"] + len(body["data"]) < body["total"]


class DidomiStream(RESTStream):
    """Full-table stream over an offset-paginated Didomi list endpoint."""

    primary_keys: tuple[str, ...] = ("id",)
    records_jsonpath = "$.data[*]"

    @property
    def emit_activate_version_messages(self) -> bool:
        """Full snapshots, so targets can drop rows Didomi no longer returns."""
        return True

    @property
    def url_base(self) -> str:  # noqa: D102
        return self.config["api_url"].rstrip("/")

    @cached_property
    def authenticator(self) -> DidomiAuthenticator:  # noqa: D102
        return DidomiAuthenticator(
            self.url_base, self.config["api_key"], self.config["api_secret"]
        )

    def get_new_paginator(self) -> BaseAPIPaginator:  # noqa: D102
        return TotalOffsetPaginator(0, self.config["page_size"])

    def get_url_params(self, context, next_page_token):  # noqa: ANN001, ANN201, ARG002, D102
        return {
            "organization_id": self.config["organization_id"],
            "$limit": self.config["page_size"],
            "$skip": next_page_token,
        }


CONSENTS = th.ObjectType(
    th.Property("purposes", th.ArrayType(th.ObjectType(additional_properties=True))),
    th.Property(
        "vendors",
        th.ObjectType(
            th.Property("enabled", th.ArrayType(th.StringType)),
            th.Property("disabled", th.ArrayType(th.StringType)),
            th.Property("enabled_li", th.ArrayType(th.StringType)),
            th.Property("disabled_li", th.ArrayType(th.StringType)),
        ),
    ),
    th.Property("channels", th.ArrayType(th.ObjectType(additional_properties=True))),
    th.Property("tcfcs", th.StringType),
    th.Property("updated_at", th.DateTimeType),
    additional_properties=True,
)


class ConsentUsersStream(DidomiStream):
    """Latest consent state per user and regulation, cursor-paginated by 100."""

    name = "consent_users"
    path = "/consents/users"
    primary_keys = ("id", "regulation")
    schema = th.PropertiesList(
        th.Property("id", th.StringType, required=True),
        th.Property("regulation", th.StringType, required=True),
        th.Property("organization_user_id", th.StringType),
        th.Property("organization_user_id_type", th.StringType),
        th.Property("organization_id", th.StringType),
        th.Property("version", th.IntegerType),
        th.Property("created_at", th.DateTimeType),
        th.Property("updated_at", th.DateTimeType),
        th.Property("email", th.StringType),
        th.Property("phone", th.StringType),
        th.Property("country", th.StringType),
        th.Property("last_seen_country", th.StringType),
        th.Property("metadata", th.ObjectType(th.Property("country", th.StringType))),
        th.Property("consents", CONSENTS),
    ).to_dict()

    @property
    def partitions(self) -> list[dict]:  # noqa: D102
        return [{"regulation": r} for r in self.config["regulations"]]

    def post_process(self, row, context=None):  # noqa: ANN001, ANN201, D102
        return {**row, "regulation": context["regulation"]}

    def get_new_paginator(self) -> BaseAPIPaginator:  # noqa: D102
        return JSONPathPaginator("$.cursor")

    def get_url_params(self, context, next_page_token):  # noqa: ANN001, ANN201, D102
        return {
            "organization_id": self.config["organization_id"],
            "regulation": context["regulation"],
            "$cursor": next_page_token,
        }


class PurposesStream(DidomiStream):
    """Data-manager purposes."""

    name = "purposes"
    path = "/metadata/purposes"
    schema = th.PropertiesList(
        th.Property("id", th.StringType, required=True),
        th.Property("organization_id", th.StringType),
        th.Property("description", th.StringType),
        th.Property("details", th.StringType),
        th.Property("reference", th.StringType),
        th.Property("created_at", th.DateTimeType),
        th.Property("updated_at", th.DateTimeType),
        th.Property("metadata", th.ObjectType(additional_properties=True)),
        th.Property("namespaces", th.ObjectType(additional_properties=True)),
        th.Property("numeric_id", th.IntegerType),
        th.Property("sdk_id", th.StringType),
        th.Property("type", th.StringType),
        th.Property("version", th.IntegerType),
        th.Property("is_spi", th.BooleanType),
        th.Property("necessary_to_generate_revenue", th.BooleanType),
        th.Property("opted_out_by_gpc", th.BooleanType),
        th.Property("regulations_id", th.ArrayType(th.StringType)),
        th.Property(
            "enabled_status_description", th.ObjectType(additional_properties=True)
        ),
        th.Property(
            "disabled_status_description", th.ObjectType(additional_properties=True)
        ),
        th.Property(
            "illustrations", th.ArrayType(th.ObjectType(additional_properties=True))
        ),
    ).to_dict()


class NoticesStream(DidomiStream):
    """Consent notices."""

    name = "notices"
    path = "/widgets/notices"
    schema = th.PropertiesList(
        th.Property("id", th.StringType, required=True),
        th.Property("organization_id", th.StringType),
        th.Property("name", th.StringType),
        th.Property("version", th.IntegerType),
        th.Property("archived_at", th.DateTimeType),
        th.Property("deployed_at", th.DateTimeType),
        th.Property("environment", th.StringType),
        th.Property("external_id", th.StringType),
        th.Property("external_source", th.StringType),
        th.Property("flow_id", th.StringType),
        th.Property("created_at", th.DateTimeType),
        th.Property("updated_at", th.DateTimeType),
    ).to_dict()


class TapDidomi(Tap):
    """Singer tap for Didomi."""

    name = "tap-didomi"

    config_jsonschema = th.PropertiesList(
        th.Property(
            "api_key", th.StringType(nullable=False), required=True, secret=True
        ),
        th.Property(
            "api_secret", th.StringType(nullable=False), required=True, secret=True
        ),
        th.Property("organization_id", th.StringType(nullable=False), required=True),
        th.Property(
            "api_url", th.StringType(nullable=False), default="https://api.didomi.io/v1"
        ),
        th.Property("page_size", th.IntegerType(nullable=False), default=100),
        th.Property(
            "regulations",
            th.ArrayType(th.StringType),
            default=["gdpr"],
            description="Didomi regulations to pull consent for, e.g. gdpr, cpra.",
        ),
    ).to_dict()

    def discover_streams(self) -> list[DidomiStream]:  # noqa: D102
        return [ConsentUsersStream(self), PurposesStream(self), NoticesStream(self)]


if __name__ == "__main__":
    TapDidomi.cli()
