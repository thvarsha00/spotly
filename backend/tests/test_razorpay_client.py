"""Unit tests for the Razorpay HTTP client using mocked HTTP responses."""

import base64
import json

import httpx
import pytest

from app.services.razorpay_client import (
    RAZORPAY_API_BASE,
    RazorpayAPIError,
    RazorpayClient,
)


KEY_ID = "rzp_test_example"
KEY_SECRET = "test_secret_value"


def make_client(handler):
    transport = httpx.MockTransport(handler)
    return RazorpayClient(
        KEY_ID,
        KEY_SECRET,
        transport=transport,
    )


def test_create_order_sends_server_side_amount_and_receipt():
    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == f"{RAZORPAY_API_BASE}/orders"

        expected_auth = base64.b64encode(
            f"{KEY_ID}:{KEY_SECRET}".encode()
        ).decode()
        assert request.headers["Authorization"] == f"Basic {expected_auth}"

        body = json.loads(request.content)
        assert body == {
            "amount": 25000,
            "currency": "INR",
            "receipt": "spotly_payment_123",
            "notes": {"hold_id": "hold-123"},
        }

        return httpx.Response(
            200,
            json={
                "id": "order_test_123",
                "amount": 25000,
                "currency": "INR",
                "receipt": "spotly_payment_123",
                "status": "created",
            },
        )

    result = make_client(handler).create_order(
        amount_paise=25000,
        currency="INR",
        receipt="spotly_payment_123",
        notes={"hold_id": "hold-123"},
    )

    assert result["id"] == "order_test_123"
    assert result["status"] == "created"


@pytest.mark.parametrize(
    "amount",
    [0, -1, True, 1.5, "100"],
)
def test_create_order_rejects_invalid_amount(amount):
    client = make_client(
        lambda request: httpx.Response(500)
    )

    with pytest.raises(ValueError):
        client.create_order(
            amount_paise=amount,
            currency="INR",
            receipt="spotly_test",
        )


def test_create_order_rejects_invalid_receipt():
    client = make_client(
        lambda request: httpx.Response(500)
    )

    with pytest.raises(ValueError):
        client.create_order(
            amount_paise=100,
            currency="INR",
            receipt="x" * 41,
        )


def test_create_order_rejects_zero_value_currency_or_bad_notes():
    client = make_client(
        lambda request: httpx.Response(500)
    )

    with pytest.raises(ValueError):
        client.create_order(
            amount_paise=100,
            currency="IND",
            receipt="spotly_test",
        )

    with pytest.raises(ValueError):
        client.create_order(
            amount_paise=100,
            currency="INR",
            receipt="spotly_test",
            notes={"hold_id": 123},
        )


def test_create_order_rejects_mismatched_provider_response():
    client = make_client(
        lambda request: httpx.Response(
            200,
            json={
                "id": "order_test_123",
                "amount": 999,
                "currency": "INR",
                "receipt": "spotly_test",
            },
        )
    )

    with pytest.raises(RazorpayAPIError, match="did not match"):
        client.create_order(
            amount_paise=1000,
            currency="INR",
            receipt="spotly_test",
        )


def test_fetch_payment_returns_matching_payment():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/v1/payments/pay_test_123"
        return httpx.Response(
            200,
            json={
                "id": "pay_test_123",
                "order_id": "order_test_123",
                "amount": 25000,
                "currency": "INR",
                "status": "captured",
            },
        )

    result = make_client(handler).fetch_payment("pay_test_123")

    assert result["status"] == "captured"
    assert result["amount"] == 25000


def test_fetch_payment_rejects_mismatched_response():
    client = make_client(
        lambda request: httpx.Response(
            200,
            json={"id": "pay_someone_else"},
        )
    )

    with pytest.raises(RazorpayAPIError, match="did not match"):
        client.fetch_payment("pay_test_123")


def test_http_error_is_sanitized():
    client = make_client(
        lambda request: httpx.Response(
            401,
            json={"error": {"description": "Sensitive provider response"}},
        )
    )

    with pytest.raises(RazorpayAPIError) as exc_info:
        client.fetch_payment("pay_test_123")

    assert "HTTP 401" in str(exc_info.value)
    assert "Sensitive provider response" not in str(exc_info.value)
    assert KEY_SECRET not in str(exc_info.value)


def test_timeout_does_not_trigger_automatic_retry():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        raise httpx.ReadTimeout("simulated timeout", request=request)

    client = make_client(handler)

    with pytest.raises(RazorpayAPIError, match="timed out"):
        client.create_order(
            amount_paise=1000,
            currency="INR",
            receipt="spotly_timeout_test",
        )

    assert calls["count"] == 1


def test_client_rejects_missing_credentials():
    with pytest.raises(ValueError):
        RazorpayClient("", KEY_SECRET)

    with pytest.raises(ValueError):
        RazorpayClient(KEY_ID, " ")

def test_fetch_orders_by_receipt_returns_exact_matches():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/v1/orders"
        assert request.url.params["receipt"] == "spotly_payment_123"

        return httpx.Response(
            200,
            json={
                "entity": "collection",
                "count": 2,
                "items": [
                    {
                        "id": "order_test_123",
                        "receipt": "spotly_payment_123",
                        "amount": 25000,
                        "currency": "INR",
                    },
                    {
                        "id": "order_other",
                        "receipt": "another_receipt",
                        "amount": 10000,
                        "currency": "INR",
                    },
                ],
            },
        )

    result = make_client(handler).fetch_orders_by_receipt(
        "spotly_payment_123"
    )

    assert len(result) == 1
    assert result[0]["id"] == "order_test_123"


def test_fetch_orders_by_receipt_returns_empty_list_when_not_found():
    client = make_client(
        lambda request: httpx.Response(
            200,
            json={"entity": "collection", "count": 0, "items": []},
        )
    )

    assert client.fetch_orders_by_receipt("spotly_missing") == []


def test_fetch_orders_by_receipt_rejects_invalid_response():
    client = make_client(
        lambda request: httpx.Response(
            200,
            json={"entity": "collection", "items": "invalid"},
        )
    )

    with pytest.raises(RazorpayAPIError, match="invalid format"):
        client.fetch_orders_by_receipt("spotly_test")


@pytest.mark.parametrize("receipt", ["", "x" * 41, None, 123])
def test_fetch_orders_by_receipt_rejects_invalid_receipt(receipt):
    client = make_client(
        lambda request: httpx.Response(500)
    )

    with pytest.raises(ValueError):
        client.fetch_orders_by_receipt(receipt)