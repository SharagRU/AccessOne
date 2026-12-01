from app.demo_checkout import approve_demo_checkout, create_demo_checkout


def test_demo_checkout_is_a_non_payment_qr_with_vendor_bill():
    checkout = create_demo_checkout("deccan")
    assert checkout["demo_only"] is True
    assert checkout["vendor"]["name"] == "Deccan Paper Wholesale"
    assert checkout["quantity"] == 100
    assert checkout["subtotal_inr"] == 3450.0
    assert checkout["tax_inr"] == 172.5
    assert checkout["amount_inr"] == 3622.5
    assert "NOT A PAYMENT" in checkout["scan_text"]
    assert checkout["qr_data_uri"].startswith("data:image/svg+xml;base64,")


def test_demo_approval_prints_fake_receipt_only():
    receipt = approve_demo_checkout("AO-DEMO-TEST")
    assert receipt["status"] == "DEMO_APPROVED"
    assert receipt["transaction_id"].startswith("TXN-DEMO-")
    assert "Simulated" in receipt["note"]


def test_unknown_demo_vendor_is_rejected():
    try:
        create_demo_checkout("unknown")
        assert False, "unknown vendor should be rejected"
    except ValueError:
        pass
