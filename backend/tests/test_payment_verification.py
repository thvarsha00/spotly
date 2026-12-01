import hashlib
import hmac

import pytest

from app.services.payment_verification import (
    PaymentVerificationError,
    validate_captured_payment,
    verify_razorpay_signature,
)


SECRET = "mock_server_secret"
ORDER_ID = "order_test_123"
PAYMENT_ID = "pay_test_456"


def make_signature():
    message = f"{ORDER_ID}|{PAYMENT_ID}".encode()
    return hmac.new(
        SECRET.encode(),
        message,
        hashlib.sha256,
    ).hexdigest()


def captured_payment(**overrides):
    data = {
        "id": PAYMENT_ID,
        "order_id": ORDER_ID,
        "amount": 37500,
        "currency": "INR",
        "status": "captured",
        "captured": True,
    }
    data.update(overrides)
    return data


def test_valid_checkout_signature_is_accepted():
    assert verify_razorpay_signature(
        ORDER_ID, PAYMENT_ID, make_signature(), SECRET
    )


@pytest.mark.parametrize(
    "order_id,payment_id,signature,secret",
    [
        ("order_wrong", PAYMENT_ID, make_signature(), SECRET),
        (ORDER_ID, "pay_wrong", make_signature(), SECRET),
        (ORDER_ID, PAYMENT_ID, "0" * 64, SECRET),
        (ORDER_ID, PAYMENT_ID, make_signature(), "wrong_secret"),
        ("", PAYMENT_ID, make_signature(), SECRET),
        (ORDER_ID, PAYMENT_ID, "", SECRET),
        (ORDER_ID, PAYMENT_ID, "not-a-signature", SECRET),
    ],
)
def test_invalid_checkout_signatures_are_rejected(
    order_id, payment_id, signature, secret
):
    assert not verify_razorpay_signature(
        order_id, payment_id, signature, secret
    )


def test_valid_captured_payment_is_accepted():
    validate_captured_payment(
        captured_payment(),
        expected_order_id=ORDER_ID,
        expected_payment_id=PAYMENT_ID,
        expected_amount_paise=37500,
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": "pay_wrong"},
        {"order_id": "order_wrong"},
        {"amount": 100},
        {"amount": True},
        {"currency": "USD"},
        {"status": "authorized"},
        {"captured": False},
        {"captured": 1},
    ],
)
def test_mismatched_or_uncaptured_payment_is_rejected(overrides):
    with pytest.raises(PaymentVerificationError):
        validate_captured_payment(
            captured_payment(**overrides),
            expected_order_id=ORDER_ID,
            expected_payment_id=PAYMENT_ID,
            expected_amount_paise=37500,
        )
