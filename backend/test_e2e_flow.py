import requests
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://127.0.0.1:5000/api"

def run_comprehensive_audit_test():
    print("==================================================")
    print("🌱 COMPREHENSIVE PRODUCTION-READINESS AUDIT & TEST")
    print("==================================================")

    # 1. Login as Farmer (Ramesh Kumar)
    print("\n[Test 1] Authenticating Farmer (ramesh@farmer.in)...")
    res = requests.post(f"{BASE_URL}/auth/login", json={"email": "ramesh@farmer.in", "password": "farmer123"})
    assert res.status_code == 200, f"Farmer login failed: {res.text}"
    farmer = res.json()["user"]
    farmer_token = res.json()["token"]
    farmer_headers = {"Authorization": f"Bearer {farmer_token}"}
    print(f"✅ Farmer Logged In: ID {farmer['id']}, Role: {farmer['role']}")

    # 2. Login as Buyer (Aakash Agro Traders)
    print("\n[Test 2] Authenticating Buyer (buyer@industry.in)...")
    res = requests.post(f"{BASE_URL}/auth/login", json={"email": "buyer@industry.in", "password": "buyer123"})
    assert res.status_code == 200, f"Buyer login failed: {res.text}"
    buyer = res.json()["user"]
    buyer_token = res.json()["token"]
    buyer_headers = {"Authorization": f"Bearer {buyer_token}"}
    print(f"✅ Buyer Logged In: ID {buyer['id']}, Role: {buyer['role']}")

    # 3. Login as Admin
    print("\n[Test 3] Authenticating Admin (admin@smartfarming.gov.in)...")
    res = requests.post(f"{BASE_URL}/auth/login", json={"email": "admin@smartfarming.gov.in", "password": "admin123"})
    assert res.status_code == 200, f"Admin login failed: {res.text}"
    admin = res.json()["user"]
    admin_token = res.json()["token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    print(f"✅ Admin Logged In: ID {admin['id']}, Role: {admin['role']}")

    # 4. Security Check: Unauthenticated access to protected endpoints
    print("\n[Test 4] Security Check: Unauthenticated access to protected APIs...")
    res = requests.get(f"{BASE_URL}/admin/verifications")
    assert res.status_code == 403, f"Expected 403 for unauthenticated admin verification, got {res.status_code}"
    res = requests.post(f"{BASE_URL}/farmer/verification", json={"id_number": "123"})
    assert res.status_code == 401, f"Expected 401 for unauthenticated farmer verification, got {res.status_code}"
    res = requests.post(f"{BASE_URL}/buy-requests", json={"stock_id": 1, "requested_quantity": 5})
    assert res.status_code == 401, f"Expected 401 for unauthenticated buy request, got {res.status_code}"
    print("✅ Unauthenticated access successfully blocked (401/403).")

    # 5. Security Check: Non-admin calling admin verification endpoint
    print("\n[Test 5] Security Check: Farmer calling admin verification endpoint...")
    res = requests.post(f"{BASE_URL}/admin/farmer-verification/{farmer['id']}", headers=farmer_headers, json={"action": "VERIFIED"})
    assert res.status_code == 403, f"Expected 403 when farmer tries admin verify, got {res.status_code}"
    print("✅ Non-admin unauthorized verification successfully blocked (403 Forbidden).")

    # 6. Security Check: Self-verification prevention
    print("\n[Test 6] Security Check: Admin self-verification prevention...")
    res = requests.post(f"{BASE_URL}/admin/farmer-verification/{admin['id']}", headers=admin_headers, json={"action": "VERIFIED"})
    assert res.status_code == 403, f"Expected 403 on self-verification, got {res.status_code}"
    print("✅ Self-verification attempt successfully blocked (403 Forbidden).")

    # 7. Farmer KYC Submission & Admin Approval
    print("\n[Test 7] Farmer submits KYC & Admin approves...")
    res = requests.post(f"{BASE_URL}/farmer/verification", headers=farmer_headers, json={
        "id_type": "Kisan Credit Card (KCC)",
        "id_number": "KCC-AP-88219",
        "farm_size": "6.0 Acres",
        "crops_grown": "Paddy, Cotton",
        "village": "Bhimavaram",
        "district": "West Godavari",
        "state": "Andhra Pradesh"
    })
    assert res.status_code in [200, 201]
    res = requests.post(f"{BASE_URL}/admin/farmer-verification/{farmer['id']}", headers=admin_headers, json={
        "action": "VERIFIED",
        "notes": "Certified by CSP Inspection Officer."
    })
    assert res.status_code == 200
    print("✅ Farmer KYC Verified.")

    # 8. Farmer creates a new crop stock lot
    print("\n[Test 8] Farmer lists 30 Quintals of Certified Basmati Rice...")
    res = requests.post(f"{BASE_URL}/farmer/listings", headers=farmer_headers, json={
        "crop_name": "Pusa Basmati 1121",
        "variety": "Export Grade",
        "quantity": 30.0,
        "unit": "Quintals",
        "price_per_unit": 3800.0,
        "harvest_date": "August 2026",
        "quality_grade": "Grade A",
        "location": "Bhimavaram Gate 3",
        "district": "West Godavari",
        "state": "Andhra Pradesh"
    })
    assert res.status_code == 201
    stock_id = res.json()["stock_id"]
    print(f"✅ Stock lot created with ID {stock_id} (PENDING_VERIFICATION).")

    # 9. Admin authenticates stock lot
    print("\n[Test 9] Admin verifies stock lot...")
    res = requests.post(f"{BASE_URL}/admin/stock-verification/{stock_id}", headers=admin_headers, json={
        "action": "VERIFIED_STOCK",
        "notes": "Moisture 11.8%, Aroma 10/10, Grain length 8.2mm."
    })
    assert res.status_code == 200
    print("✅ Stock lot authenticated as VERIFIED_STOCK.")

    # 10. Marketplace Security: Zero, Negative & Invalid Quantity Validation
    print("\n[Test 10] Marketplace Security: Testing zero, negative & invalid quantities...")
    res = requests.post(f"{BASE_URL}/buy-requests", headers=buyer_headers, json={"stock_id": stock_id, "requested_quantity": 0})
    assert res.status_code == 400, f"Expected 400 for zero quantity, got {res.status_code}"
    res = requests.post(f"{BASE_URL}/buy-requests", headers=buyer_headers, json={"stock_id": stock_id, "requested_quantity": -5})
    assert res.status_code == 400, f"Expected 400 for negative quantity, got {res.status_code}"
    print("✅ Zero and negative quantities strictly rejected (400 Bad Request).")

    # 11. Marketplace Security: Overselling Prevention (Requesting > Available Stock)
    print("\n[Test 11] Marketplace Security: Testing overselling (Requesting 50 Quintals when only 30 available)...")
    res = requests.post(f"{BASE_URL}/buy-requests", headers=buyer_headers, json={"stock_id": stock_id, "requested_quantity": 50})
    assert res.status_code == 400, f"Expected 400 for overselling request, got {res.status_code}"
    print("✅ Overselling request strictly blocked by backend validation (400 Bad Request).")

    # 12. Marketplace Security: Farmer buying own stock prevention
    print("\n[Test 12] Marketplace Security: Farmer attempting to buy own crop stock...")
    res = requests.post(f"{BASE_URL}/buy-requests", headers=farmer_headers, json={"stock_id": stock_id, "requested_quantity": 5})
    assert res.status_code == 400, f"Expected 400 when buying own stock, got {res.status_code}"
    print("✅ Self-purchasing attempt strictly blocked (400 Bad Request).")

    # 13. Marketplace Security: Public API Data Sanitization
    print("\n[Test 13] Privacy & Security: Verifying public marketplace API does not expose sensitive documents...")
    res = requests.get(f"{BASE_URL}/marketplace/crops/{stock_id}")
    assert res.status_code == 200
    crop_payload = res.json()["crop"]
    assert "password_hash" not in crop_payload, "Security leak: password_hash found in public API"
    assert "id_proof_number" not in crop_payload, "Security leak: id_proof_number found in public API"
    assert "security_answer" not in crop_payload, "Security leak: security_answer found in public API"
    print("✅ Public API confirmed clean: sensitive farmer credentials & docs omitted.")

    # 14. Valid Buy Request & Atomic Deduction
    print("\n[Test 14] Buyer submits valid request for 10 Quintals...")
    res = requests.post(f"{BASE_URL}/buy-requests", headers=buyer_headers, json={
        "stock_id": stock_id,
        "requested_quantity": 10.0,
        "proposed_price": 3800.0,
        "message": "Export order packing required.",
        "pickup_option": "Self Pickup"
    })
    assert res.status_code == 201
    req_id = res.json()["request_id"]

    # Farmer accepts
    res = requests.post(f"{BASE_URL}/farmer/buy-requests/{req_id}/action", headers=farmer_headers, json={"action": "accept"})
    assert res.status_code == 200
    order_number = res.json()["order_number"]

    # Check inventory
    res = requests.get(f"{BASE_URL}/marketplace/crops/{stock_id}")
    stock_after = res.json()["crop"]
    assert stock_after["available_quantity"] == 20.0, f"Expected 20 available, got {stock_after['available_quantity']}"
    assert stock_after["sold_quantity"] == 10.0, f"Expected 10 sold, got {stock_after['sold_quantity']}"
    print(f"✅ Atomic stock deduction verified: 30.0 -> Available: 20.0, Sold: 10.0. Order: {order_number}")

    print("\n==================================================")
    print("🎉 ALL PRODUCTION-READINESS SECURITY & LIFECYCLE AUDIT TESTS PASSED!")
    print("==================================================")

if __name__ == "__main__":
    run_comprehensive_audit_test()
