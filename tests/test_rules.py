from app.main import evaluate_refund


def make_order(
    amount=1000,
    days_since_purchase=5,
    previous_refunds=0,
):
    return {
        "amount": amount,
        "days_since_purchase": days_since_purchase,
        "previous_refunds": previous_refunds,
    }


def test_missing_delivery_requires_manual_review():
    result = evaluate_refund(
        make_order(),
        "My parcel says delivered but I never received it",
    )

    assert result["status"] == "manual_review"
    assert "missing_delivery_verification" in result["risk_flags"]


def test_damaged_product_requires_manual_review():
    result = evaluate_refund(
        make_order(),
        "The product arrived damaged",
    )

    assert result["status"] == "manual_review"
    assert "product_issue_review" in result["risk_flags"]


def test_purchase_outside_30_day_window_is_ineligible():
    result = evaluate_refund(
        make_order(days_since_purchase=42),
        "I want to return this product",
    )

    assert result["status"] == "ineligible"
    assert "outside_refund_window" in result["risk_flags"]


def test_high_value_refund_requires_manual_review():
    result = evaluate_refund(
        make_order(amount=5000),
        "I changed my mind",
    )

    assert result["status"] == "manual_review"
    assert "high_value_refund" in result["risk_flags"]


def test_three_previous_refunds_require_manual_review():
    result = evaluate_refund(
        make_order(previous_refunds=3),
        "I changed my mind",
    )

    assert result["status"] == "manual_review"
    assert "high_refund_history" in result["risk_flags"]


def test_ordinary_request_passes_demo_rules():
    result = evaluate_refund(
        make_order(),
        "I changed my mind",
    )

    assert result["status"] == "eligible"
    assert result["risk_flags"] == []


def test_empty_reason_requires_manual_review():
    result = evaluate_refund(make_order(), "")

    assert result["status"] == "manual_review"
    assert "missing_reason" in result["risk_flags"]


def test_exactly_30_days_is_inside_refund_window():
    result = evaluate_refund(
        make_order(days_since_purchase=30),
        "I changed my mind",
    )

    assert result["status"] == "eligible"


def test_missing_item_from_package_requires_manual_review():
    result = evaluate_refund(
        make_order(),
        "An item is missing from my delivered order.",
    )

    assert result["status"] == "manual_review"
    assert "missing_delivery_verification" in result["risk_flags"]


def test_expired_item_requires_manual_review():
    result = evaluate_refund(
        make_order(),
        "The item delivered was expired.",
    )

    assert result["status"] == "manual_review"
    assert "product_issue_review" in result["risk_flags"]
