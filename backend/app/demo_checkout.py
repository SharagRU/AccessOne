from __future__ import annotations

import base64
import io
import secrets
from datetime import datetime, timezone
from typing import Any


DEMO_VENDORS = {
    "metro": {"name": "Metro Stationery Mart", "unit_price_inr": 38.0, "moq": 50, "delivery_days": 2},
    "deccan": {"name": "Deccan Paper Wholesale", "unit_price_inr": 34.5, "moq": 100, "delivery_days": 3},
}


def create_demo_checkout(vendor_id: str) -> dict[str, Any]:
    if vendor_id not in DEMO_VENDORS:
        raise ValueError("Choose one of the available demo vendors.")
    vendor = DEMO_VENDORS[vendor_id]
    quantity = 100
    unit_price = vendor["unit_price_inr"]
    subtotal = round(quantity * unit_price, 2)
    tax = round(subtotal * 0.05, 2)
    amount = round(subtotal + tax, 2)
    reference = f"AO-DEMO-{secrets.token_hex(4).upper()}"
    payload = f"ACCESSONE DEMO ONLY - NOT A PAYMENT|{reference}|INR {amount}"
    try:
        import qrcode
        import qrcode.image.svg
        qr = qrcode.QRCode(version=3, box_size=6, border=3)
        qr.add_data(payload)
        qr.make(fit=True)
        image = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
        buffer = io.BytesIO()
        image.save(buffer)
        qr_data_uri = "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    except ImportError:
        qr_data_uri = ""
    return {"reference": reference, "vendor": vendor, "quantity": quantity, "unit_price_inr": unit_price, "subtotal_inr": subtotal, "tax_inr": tax, "amount_inr": amount, "currency": "INR", "status": "awaiting_demo_scan", "created_at": datetime.now(timezone.utc).isoformat(), "qr_data_uri": qr_data_uri, "scan_text": payload, "demo_only": True, "notice": "Demo visual only. This is not a real QR payment code and cannot transfer money."}


def approve_demo_checkout(reference: str) -> dict[str, Any]:
    return {"reference": reference, "status": "DEMO_APPROVED", "transaction_id": f"TXN-DEMO-{secrets.token_hex(5).upper()}", "payer_vpa": "demo.payer@accessone.test", "payee_vpa": "accessone.vendor@demo.test", "timestamp": datetime.now(timezone.utc).isoformat(), "note": "Simulated approval only. No payment was initiated or received."}
