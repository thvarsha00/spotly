"""Server-side Razorpay payment verification helpers."""

import hashlib
import hmac
import re
from typing import Any, Mapping


class PaymentVerificationError(ValueError):
    """Raised when provider payment details cannot be trusted."""


def verify_razorpay_signature(
    order_id: str,
    payment_id: str,
    signature: str,
    key_secret: str,
) -> bool:
    """Verify Razorpay Checkout's order_id|payment_id HMAC signature."""

    values = (order_id, payment_id, signature, key_secret)
    if any(not isinstance(value, str) or not value.strip() for value in values):
        return False

    if not re.fullmatch(r"[0-9a-f]{64}", signature):
        return False

    message = f"{order_id}|{payment_id}".encode("utf-8")
    secret = key_secret.encode("utf-8")

    expected = hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected, signature)


def validate_captured_payment(
    payment: Mapping[str, Any],
    *,
    expected_order_id: str,
    expected_payment_id: str,
    expected_amount_paise: int,
    expected_currency: str = "INR",
) -> None:
    """Validate the authoritative payment object fetched from Razorpay."""

    if not isinstance(payment, Mapping):
        raise PaymentVerificationError("Invalid payment response")

    if payment.get("id") != expected_payment_id:
        raise PaymentVerificationError("Payment ID mismatch")

    if payment.get("order_id") != expected_order_id:
        raise PaymentVerificationError("Order ID mismatch")

    amount = payment.get("amount")
    if (
        isinstance(amount, bool)
        or not isinstance(amount, int)
        or amount != expected_amount_paise
    ):
        raise PaymentVerificationError("Payment amount mismatch")

    if payment.get("currency") != expected_currency:
        raise PaymentVerificationError("Payment currency mismatch")

    if payment.get("status") != "captured" or payment.get("captured") is not True:
        raise PaymentVerificationError("Payment has not been captured")
