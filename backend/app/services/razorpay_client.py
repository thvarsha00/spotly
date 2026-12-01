"""Small, server-side HTTP client for the Razorpay API.

This module does not create bookings or modify ticket inventory.
It deliberately does not retry order creation after network failures.
"""

from typing import Any
from urllib.parse import quote

import httpx


RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


class RazorpayAPIError(RuntimeError):
    """Sanitized error returned by the Razorpay API client."""


class RazorpayClient:
    def __init__(
        self,
        key_id: str,
        key_secret: str,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not key_id or not key_id.strip():
            raise ValueError("Razorpay key ID is required")
        if not key_secret or not key_secret.strip():
            raise ValueError("Razorpay key secret is required")
        if timeout <= 0:
            raise ValueError("Timeout must be greater than zero")

        self._key_id = key_id
        self._key_secret = key_secret
        self._timeout = timeout
        self._transport = transport

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        try:
            with httpx.Client(
                auth=(self._key_id, self._key_secret),
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = client.request(
                    method,
                    f"{RAZORPAY_API_BASE}{path}",
                    json=payload,
                    params=params,
                )
                response.raise_for_status()

        except httpx.TimeoutException as exc:
            raise RazorpayAPIError(
                "Razorpay request timed out. Reconcile the request before retrying."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RazorpayAPIError(
                f"Razorpay returned HTTP {exc.response.status_code}."
            ) from exc
        except httpx.HTTPError as exc:
            raise RazorpayAPIError(
                "Could not communicate with Razorpay."
            ) from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise RazorpayAPIError(
                "Razorpay returned an invalid JSON response."
            ) from exc

        if not isinstance(data, dict):
            raise RazorpayAPIError(
                "Razorpay returned an unexpected response format."
            )

        return data

    def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if isinstance(amount_paise, bool) or not isinstance(amount_paise, int):
            raise ValueError("Amount must be an integer number of paise")
        if amount_paise <= 0:
            raise ValueError("Amount must be greater than zero")
        if not isinstance(currency, str) or currency.upper() != "INR":
            raise ValueError("Only INR currency is supported")
        if not isinstance(receipt, str) or not receipt or len(receipt) > 40:
            raise ValueError("Receipt must contain between 1 and 40 characters")

        payload: dict[str, Any] = {
            "amount": amount_paise,
            "currency": currency.upper(),
            "receipt": receipt,
        }

        if notes is not None:
            if not isinstance(notes, dict) or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in notes.items()
            ):
                raise ValueError("Order notes must contain string keys and values")
            payload["notes"] = notes

        data = self._request("POST", "/orders", payload)

        if (
            not isinstance(data.get("id"), str)
            or not data["id"]
            or data.get("amount") != amount_paise
            or data.get("currency") != currency.upper()
            or data.get("receipt") != receipt
        ):
            raise RazorpayAPIError(
                "Razorpay order response did not match the requested order."
            )

        return data

    def fetch_orders_by_receipt(self, receipt: str) -> list[dict[str, Any]]:
        """Find existing Razorpay orders for a Spotly receipt.

        This is a read-only recovery operation. It never creates another order.
        """
        if not isinstance(receipt, str) or not receipt or len(receipt) > 40:
            raise ValueError("Receipt must contain between 1 and 40 characters")

        data = self._request(
            "GET",
            "/orders",
            params={"receipt": receipt},
        )

        items = data.get("items")

        if not isinstance(items, list):
            raise RazorpayAPIError(
                "Razorpay order-list response had an invalid format."
            )

        matches: list[dict[str, Any]] = []

        for item in items:
            if not isinstance(item, dict):
                raise RazorpayAPIError(
                    "Razorpay order-list response contained an invalid order."
                )

            if item.get("receipt") == receipt:
                if not isinstance(item.get("id"), str) or not item["id"]:
                    raise RazorpayAPIError(
                        "Razorpay returned a matching order without a valid ID."
                    )
                matches.append(item)

        return matches

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        if not isinstance(payment_id, str) or not payment_id.strip():
            raise ValueError("Payment ID is required")

        encoded_id = quote(payment_id, safe="")
        data = self._request("GET", f"/payments/{encoded_id}")

        if data.get("id") != payment_id:
            raise RazorpayAPIError(
                "Razorpay payment response did not match the requested payment."
            )

        return data