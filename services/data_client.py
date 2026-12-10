"""Read-only data access layer for the Hack4Biz AI Merchant Revenue Assurance app.

This client deliberately performs no financial calculations and exposes no write
or payment-execution methods. The API paths mirror the team's *draft* V1 contract;
confirm request/response schemas with Dev 1 before switching to API mode.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

import requests


class DataClientError(RuntimeError):
    """Base error for data access and response validation failures."""


class DataNotFoundError(DataClientError):
    """Requested resource or local mock file does not exist."""


class DataAccessDeniedError(DataClientError):
    """Requested merchant/order is outside the permitted merchant scope."""


class DataAPIError(DataClientError):
    """The remote API returned an unsuccessful or unusable response."""


class DataClient:
    """Read-only adapter for local JSON fixtures or Dev 1's FastAPI backend.

    Args:
        mode: ``mock`` or ``api``. Defaults to ``DATA_MODE`` (then ``mock``).
        mock_dir: Folder containing existing JSON fixture files.
        base_url: FastAPI base URL. Defaults to ``API_BASE_URL``.
        timeout: Per-request timeout in seconds.
        allowed_merchant_ids: Optional UI/tool-layer allow-list. This is only
            defense in depth; backend authorization remains mandatory.
        bearer_token: Optional API token. Prefer environment variable
            ``API_BEARER_TOKEN``; never hard-code secrets in source control.
        session: Optional requests-compatible session, useful for tests.
    """

    MOCK_FILES: dict[str, tuple[str, ...]] = {
        "merchants": ("merchants.json", "merchant_list.json"),
        "summary": ("merchant_summary.json", "merchant_summaries.json"),
        "channels": ("channels.json", "merchant_channels.json", "channel_summary.json"),
        "orders": ("orders.json", "order_list.json"),
        "exceptions": ("exceptions.json", "merchant_exceptions.json"),
        "order": ("order_detail.json", "orders_detail.json"),
        "evidence": ("order_evidence.json", "evidence.json"),
    }

    def __init__(
        self,
        mode: str | None = None,
        mock_dir: str | Path | None = None,
        base_url: str | None = None,
        timeout: float = 10.0,
        allowed_merchant_ids: Iterable[str] | None = None,
        bearer_token: str | None = None,
        session: requests.Session | None = None,
    ) -> None:
        selected_mode = (mode or os.getenv("DATA_MODE", "mock")).strip().lower()
        if selected_mode in {"real", "real_api", "live"}:
            selected_mode = "api"
        if selected_mode not in {"mock", "api"}:
            raise ValueError("mode must be either 'mock' or 'api'.")
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero.")

        self.mode = selected_mode
        self.mock_dir = Path(mock_dir or os.getenv("MOCK_DATA_DIR", "mocks"))
        self.base_url = (base_url or os.getenv("API_BASE_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.timeout = float(timeout)
        self.allowed_merchant_ids = (
            set(allowed_merchant_ids) if allowed_merchant_ids is not None else None
        )
        self.bearer_token = bearer_token or os.getenv("API_BEARER_TOKEN")
        self.session = session or requests.Session()

    @classmethod
    def from_env(cls, **overrides: Any) -> "DataClient":
        """Create a client using the documented environment variables."""
        return cls(**overrides)

    # ---------- Common validation and response helpers ----------
    def _check_merchant_access(self, merchant_id: str) -> None:
        if not merchant_id or not isinstance(merchant_id, str):
            raise ValueError("merchant_id must be a non-empty string.")
        if self.allowed_merchant_ids is not None and merchant_id not in self.allowed_merchant_ids:
            raise DataAccessDeniedError(f"Access to merchant '{merchant_id}' is not permitted.")

    @staticmethod
    def _unwrap(payload: Any) -> Any:
        """Unwrap a common {data: ...} API envelope without altering records."""
        if isinstance(payload, dict) and set(payload).issuperset({"data"}):
            return payload["data"]
        return payload

    @classmethod
    def _records(cls, payload: Any, resource: str) -> list[dict[str, Any]]:
        payload = cls._unwrap(payload)
        if isinstance(payload, list):
            if not all(isinstance(item, dict) for item in payload):
                raise DataClientError(f"'{resource}' must contain only JSON objects.")
            return payload
        if isinstance(payload, dict):
            for key in ("items", "results", "records"):
                value = payload.get(key)
                if isinstance(value, list):
                    if not all(isinstance(item, dict) for item in value):
                        raise DataClientError(f"'{resource}.{key}' must contain only JSON objects.")
                    return value
            return [payload]
        raise DataClientError(f"Expected '{resource}' to be a JSON object or list of objects.")

    @staticmethod
    def _require_object(payload: Any, resource: str) -> dict[str, Any]:
        payload = DataClient._unwrap(payload)
        if not isinstance(payload, dict):
            raise DataClientError(f"'{resource}' response must be a JSON object.")
        return payload

    def _read_mock(self, resource: str, *, required: bool = True) -> Any | None:
        for filename in self.MOCK_FILES[resource]:
            path = self.mock_dir / filename
            if not path.is_file():
                continue
            try:
                with path.open("r", encoding="utf-8") as handle:
                    return json.load(handle)
            except json.JSONDecodeError as exc:
                raise DataClientError(
                    f"Invalid JSON in '{path}' at line {exc.lineno}, column {exc.colno}."
                ) from exc
            except OSError as exc:
                raise DataClientError(f"Cannot read mock file '{path}': {exc}") from exc
        if required:
            expected = ", ".join(self.MOCK_FILES[resource])
            raise DataNotFoundError(
                f"Mock resource '{resource}' is missing in '{self.mock_dir}'. "
                f"Expected one of: {expected}. No business data was generated."
            )
        return None

    def _request(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        headers = {"Accept": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        try:
            response = self.session.get(
                f"{self.base_url}{endpoint}", params=params,
                headers=headers, timeout=self.timeout,
            )
        except requests.Timeout as exc:
            raise DataAPIError(f"API request timed out after {self.timeout:g}s: {endpoint}") from exc
        except requests.RequestException as exc:
            raise DataAPIError(f"API request failed for {endpoint}: {exc}") from exc

        if response.status_code == 404:
            raise DataNotFoundError(f"API resource not found: {endpoint}")
        if response.status_code in (401, 403):
            raise DataAccessDeniedError(f"API denied access to resource: {endpoint}")
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise DataAPIError(
                f"API returned HTTP {response.status_code} for {endpoint}."
            ) from exc
        try:
            return self._unwrap(response.json())
        except (ValueError, requests.exceptions.JSONDecodeError) as exc:
            raise DataAPIError(f"API returned invalid JSON for {endpoint}.") from exc

    @staticmethod
    def _merchant_rows(rows: list[dict[str, Any]], merchant_id: str, resource: str) -> list[dict[str, Any]]:
        # Fail closed: never return unscoped records from a merchant-specific query.
        scoped = [row for row in rows if row.get("merchant_id") == merchant_id]
        return scoped

    @staticmethod
    def _path_id(value: str, field: str) -> str:
        if not value or not isinstance(value, str):
            raise ValueError(f"{field} must be a non-empty string.")
        return quote(value, safe="")

    # ---------- Public read-only methods ----------
    def list_merchants(self) -> list[dict[str, Any]]:
        """Read GET /api/v1/merchants."""
        if self.mode == "api":
            rows = self._records(self._request("/api/v1/merchants"), "merchants")
        else:
            payload = self._read_mock("merchants", required=False)
            if payload is not None:
                rows = self._records(payload, "merchants")
            else:
                # Derive only merchant identities actually present in summary data.
                summaries = self._records(self._read_mock("summary"), "merchant summaries")
                rows = [
                    {k: row[k] for k in ("merchant_id", "merchant_name", "name") if k in row}
                    for row in summaries if row.get("merchant_id")
                ]
        if self.allowed_merchant_ids is not None:
            rows = [row for row in rows if row.get("merchant_id") in self.allowed_merchant_ids]
        return rows

    def get_merchant_summary(self, merchant_id: str) -> dict[str, Any]:
        """Read GET /api/v1/merchants/{merchant_id}/summary."""
        self._check_merchant_access(merchant_id)
        if self.mode == "api":
            result = self._require_object(
                self._request(f"/api/v1/merchants/{self._path_id(merchant_id, 'merchant_id')}/summary"),
                "merchant summary",
            )
        else:
            rows = self._records(self._read_mock("summary"), "merchant summaries")
            matches = self._merchant_rows(rows, merchant_id, "summary")
            if not matches:
                raise DataNotFoundError(f"No summary found for merchant '{merchant_id}'.")
            if len(matches) > 1:
                raise DataClientError(f"Multiple summary records found for merchant '{merchant_id}'.")
            result = matches[0]
        if result.get("merchant_id") != merchant_id:
            raise DataAccessDeniedError("Summary response is outside the requested merchant scope.")
        return result

    def get_merchant_channels(self, merchant_id: str) -> list[dict[str, Any]]:
        """Read GET /api/v1/merchants/{merchant_id}/channels."""
        self._check_merchant_access(merchant_id)
        if self.mode == "api":
            rows = self._records(self._request(
                f"/api/v1/merchants/{self._path_id(merchant_id, 'merchant_id')}/channels"
            ), "channels")
            if any(row.get("merchant_id") != merchant_id for row in rows):
                raise DataAccessDeniedError("Channels response contains another merchant's data.")
            return rows
        rows = self._records(self._read_mock("channels"), "channels")
        return self._merchant_rows(rows, merchant_id, "channels")

    def list_orders(self, merchant_id: str) -> list[dict[str, Any]]:
        """Read GET /api/v1/merchants/{merchant_id}/orders."""
        self._check_merchant_access(merchant_id)
        if self.mode == "api":
            rows = self._records(self._request(
                f"/api/v1/merchants/{self._path_id(merchant_id, 'merchant_id')}/orders"
            ), "orders")
        else:
            payload = self._read_mock("orders", required=False)
            if payload is None:
                raise DataNotFoundError(
                    f"No orders file found in '{self.mock_dir}'. A single order detail is not an order list."
                )
            rows = self._records(payload, "orders")
        if any(row.get("merchant_id") != merchant_id for row in rows):
            if self.mode == "api":
                raise DataAccessDeniedError("Orders response contains another merchant's data.")
        return self._merchant_rows(rows, merchant_id, "orders")

    def list_exceptions(self, merchant_id: str) -> list[dict[str, Any]]:
        """Read GET /api/v1/merchants/{merchant_id}/exceptions."""
        self._check_merchant_access(merchant_id)
        if self.mode == "api":
            rows = self._records(self._request(
                f"/api/v1/merchants/{self._path_id(merchant_id, 'merchant_id')}/exceptions"
            ), "exceptions")
            if any(row.get("merchant_id") != merchant_id for row in rows):
                raise DataAccessDeniedError("Exceptions response contains another merchant's data.")
            return rows
        rows = self._records(self._read_mock("exceptions"), "exceptions")
        return self._merchant_rows(rows, merchant_id, "exceptions")

    def get_order(self, merchant_id: str, order_id: str) -> dict[str, Any]:
        """Read GET /api/v1/merchants/{merchant_id}/orders/{order_id}."""
        self._check_merchant_access(merchant_id)
        merchant_part = self._path_id(merchant_id, "merchant_id")
        order_part = self._path_id(order_id, "order_id")
        if self.mode == "api":
            result = self._require_object(
                self._request(f"/api/v1/merchants/{merchant_part}/orders/{order_part}"),
                "order detail",
            )
        else:
            payload = self._read_mock("order", required=False)
            if payload is None:
                payload = self._read_mock("orders")
            rows = self._records(payload, "order detail")
            matches = [r for r in rows if r.get("merchant_id") == merchant_id and r.get("order_id") == order_id]
            if not matches:
                raise DataNotFoundError(f"Order '{order_id}' for merchant '{merchant_id}' was not found.")
            if len(matches) > 1:
                raise DataClientError(f"Multiple records found for order '{order_id}'.")
            result = matches[0]
        if result.get("merchant_id") != merchant_id or result.get("order_id") != order_id:
            raise DataAccessDeniedError("Order detail response does not match the requested merchant/order.")
        return result

    def get_order_evidence(self, merchant_id: str, order_id: str) -> list[dict[str, Any]]:
        """Read GET /api/v1/merchants/{merchant_id}/orders/{order_id}/evidence."""
        self._check_merchant_access(merchant_id)
        merchant_part = self._path_id(merchant_id, "merchant_id")
        order_part = self._path_id(order_id, "order_id")
        if self.mode == "api":
            rows = self._records(self._request(
                f"/api/v1/merchants/{merchant_part}/orders/{order_part}/evidence"
            ), "order evidence")
            for row in rows:
                if row.get("merchant_id") != merchant_id or row.get("order_id") != order_id:
                    raise DataAccessDeniedError("Evidence response contains data outside the requested scope.")
            return rows

        payload = self._read_mock("evidence", required=False)
        if payload is not None:
            rows = self._records(payload, "order evidence")
            return [r for r in rows if r.get("merchant_id") == merchant_id and r.get("order_id") == order_id]
        order = self.get_order(merchant_id, order_id)
        evidence = order.get("evidence")
        if evidence is None:
            raise DataNotFoundError("Evidence field is absent; absence is not treated as proof of no evidence.")
        if not isinstance(evidence, list) or not all(isinstance(item, dict) for item in evidence):
            raise DataClientError("Order 'evidence' field must be a list of JSON objects.")
        return evidence
