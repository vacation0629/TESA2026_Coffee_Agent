"""Market API client. Writes are reconciled by the caller before retrying."""
import math
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx


class MarketError(Exception):
    def __init__(self, status: int, body: dict, retry_after: float = 0):
        error = body.get("error") or {}
        if not isinstance(error, dict):
            error = {}
        self.status = status
        self.code = error.get("code", f"HTTP_{status}")
        self.allowed = error.get("allowed") or {}
        self.retry_after = retry_after
        super().__init__(self.code)

    @property
    def transient(self) -> bool:
        return self.status in (0, 408, 429) or self.status >= 500


def retry_seconds(response: httpx.Response, body: dict) -> float:
    error = body.get("error")
    allowed = error.get("allowed") if isinstance(error, dict) else None
    values = [response.headers.get("Retry-After")]
    if isinstance(allowed, dict):
        values.append(allowed.get("retry_after_s"))
    delays = [1.0]
    for value in values:
        if value is None:
            continue
        try:
            delay = float(value)
        except (TypeError, ValueError):
            try:
                date = parsedate_to_datetime(str(value))
                delay = (date - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                continue
        if math.isfinite(delay) and delay >= 0:
            delays.append(delay)
    return max(delays)


def invalid_response() -> MarketError:
    return MarketError(0, {"error": {"code": "INVALID_RESPONSE"}})


class Market:
    def __init__(self, base_url: str, key: str, timeout: float = 4.0):
        self.base_url = base_url.rstrip("/")
        self.http = httpx.Client(base_url=self.base_url, timeout=timeout, follow_redirects=False,
                                 headers={"Authorization": f"Bearer {key}",
                                          "User-Agent": "coffee-agent/2.0"})
        self.next_request_at = 0.0

    def call(self, method: str, path: str, json=None, params=None):
        # Stay below the documented 5 requests/sec, including refreshes and repairs.
        time.sleep(max(0.0, self.next_request_at - time.monotonic()))
        self.next_request_at = time.monotonic() + 0.25
        try:
            response = self.http.request(method, path, json=json, params=params)
        except httpx.RequestError as error:
            raise MarketError(0, {"error": {"code": type(error).__name__}}) from None
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = None
        if not 200 <= response.status_code < 300:
            error_body = body if isinstance(body, dict) else {}
            delay = retry_seconds(response, error_body) if response.status_code == 429 else 0.0
            if delay:
                self.next_request_at = max(self.next_request_at, time.monotonic() + delay)
            raise MarketError(response.status_code, error_body, delay)
        if not isinstance(body, dict):
            raise invalid_response()
        return body

    def state(self) -> dict:
        state = self.call("GET", "/v1/state")
        if not {"phase", "lots", "rfqs", "my_open_offers"} <= state.keys():
            raise invalid_response()
        return state

    def calendar(self) -> dict:
        calendar = self.call("GET", "/v1/calendar")
        if not isinstance(calendar.get("rules"), dict) or not isinstance(calendar.get("calendar"), list):
            raise invalid_response()
        return calendar

    def appraise(self, items: list[dict]) -> dict:
        return self.call("POST", "/v1/appraisals", json={"items": items})

    def offer_batch(self, offers: list[dict], replace_existing: bool = False) -> dict:
        body = self.call("POST", "/v1/offers:batch", json={"offers": offers,
                                                         "replace_existing": replace_existing})
        receipts = body.get("offers")
        if not isinstance(receipts, list) or len(receipts) != len(offers) or any(
            not isinstance(row, dict) or not {"offer_id", "lot_id", "rfq_id", "kg", "price_per_kg"} <= row.keys()
            for row in receipts
        ):
            raise invalid_response()
        return body

    def offer(self, offer: dict) -> dict:
        return self.call("POST", "/v1/offers", json=offer)

    def close(self) -> None:
        self.http.close()
