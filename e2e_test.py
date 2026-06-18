import requests
import time
import sys
import subprocess
import json

BASE_URL = "http://localhost:5000/api/v1"

def print_step(title, method, url, json_payload=None, headers=None, session=None):
    print("\n" + "="*60)
    print(f"[STEP] {title}")
    print("-" * 60)
    print(f"--> REQUEST: {method} {url}")
    
    if json_payload:
        print("[PAYLOAD]:")
        print(json.dumps(json_payload, indent=2))
        
    s = session if session else requests
    resp = s.request(method, url, json=json_payload, headers=headers)
    
    print(f"\n<-- RESPONSE (Status: {resp.status_code}):")
    try:
        print(json.dumps(resp.json(), indent=2))
    except Exception:
        print(resp.text)
    print("="*60)
    return resp

# Generate unique email to avoid conflict on repeated runs
unique_email = f"jane_{int(time.time())}@example.com"

# --- 6.1 Register ---
register_payload = {
    "email": unique_email,
    "password": "SecurePass1",
    "full_name": "Jane Tan",
    "privacy_policy_accepted": True
}
resp = print_step("6.1 Register", "POST", f"{BASE_URL}/auth/register", json_payload=register_payload)
user_id = resp.json()["data"]["id"]

# --- 6.2 Verify email ---
print("\n" + "="*60)
print("[STEP] 6.2 Verify email")
print("-" * 60)
print(f"--> EXECUTING: scripts/verify_email.py {user_id}")
# We capture stderr so warnings about Alembic/SQLAlchemy don't pollute the output
result = subprocess.run([sys.executable, "scripts/verify_email.py", user_id], capture_output=True, text=True)
print(f"\n<-- COMMAND OUTPUT:")
print(result.stdout.strip())
print("="*60)

# --- 6.3 Log in ---
session = requests.Session()
login_payload = {
    "email": unique_email,
    "password": "SecurePass1"
}
resp = print_step("6.3 Log in", "POST", f"{BASE_URL}/auth/login", json_payload=login_payload, session=session)
token = resp.json()["data"]["access_token"]
headers = {"Authorization": f"Bearer {token}"}

# --- 6.4 Create project ---
project_payload = {
    "name": "Sengkang 4-Room Reno",
    "property_type": "hdb",
    "estimated_start": "2026-09-01"
}
resp = print_step("6.4 Create project", "POST", f"{BASE_URL}/projects/", json_payload=project_payload, headers=headers, session=session)
project_id = resp.json()["data"]["id"]

# --- 6.5 Add room ---
room_payload = {
    "room_type": "kitchen",
    "name": "Open Kitchen",
    "size_sqm": 12
}
resp = print_step("6.5 Add room", "POST", f"{BASE_URL}/projects/{project_id}/rooms", json_payload=room_payload, headers=headers, session=session)
room_id = resp.json()["data"]["id"]

# Set styles
styles_payload = {
    "styles": ["modern", "minimalist"]
}
resp = print_step("Set styles", "POST", f"{BASE_URL}/rooms/{room_id}/styles", json_payload=styles_payload, headers=headers, session=session)

# --- 6.6 AI Generate ---
resp = print_step("6.6 AI Generate", "POST", f"{BASE_URL}/rooms/{room_id}/ai/generate", headers=headers, session=session)
task_id = resp.json()["data"]["task_id"]

# Poll for completion
print("\n" + "="*60)
print("[STEP] Polling for AI Image Completion")
print("-" * 60)
for i in range(10):
    print(f"Polling attempt {i+1}...")
    # Hide output for polling to avoid clutter, only show final success
    resp = session.get(f"{BASE_URL}/rooms/{room_id}/ai/status/{task_id}", headers=headers)
    data = resp.json()["data"]
    if data["status"] == "completed":
        print(f"\n[SUCCESS] AI GENERATION COMPLETED!")
        print(f"Image URL: {data['signed_url']}")
        break
    time.sleep(1)
print("="*60)

# --- 6.7 Packages ---
resp = print_step("6.7 List Packages", "GET", f"{BASE_URL}/packages", headers=headers, session=session)
tier_id = resp.json()["data"]["packages"][0]["id"]
print(f"   [Selected Tier ID]: {tier_id}")

# --- 6.8 Quotation ---
quotation_payload = {
    "project_id": project_id,
    "package_tier_id": tier_id
}
resp = print_step("6.8 Generate Quotation", "POST", f"{BASE_URL}/quotations/", json_payload=quotation_payload, headers=headers, session=session)
quotation_id = resp.json()["data"]["id"]

# --- 6.9 Admin review ---
with open(".env") as f:
    env_content = f.read()
admin_pass = [line.split("=")[1] for line in env_content.splitlines() if line.startswith("ADMIN_PASSWORD")][0].strip('"\'')

admin_session = requests.Session()
admin_login_payload = {
    "email": "admin@domiq.sg",
    "password": admin_pass
}
resp = print_step("6.9.1 Admin Login", "POST", f"{BASE_URL}/auth/login", json_payload=admin_login_payload, session=admin_session)
admin_token = resp.json()["data"]["access_token"]
admin_headers = {"Authorization": f"Bearer {admin_token}"}

resp = print_step("6.9.2 Admin View Quotation", "GET", f"{BASE_URL}/admin/quotations/{quotation_id}", headers=admin_headers, session=admin_session)
print(f"   [Quotation Status]: {resp.json()['data']['status']}")

resp = print_step("6.9.3 Admin Finalise Quotation", "POST", f"{BASE_URL}/admin/quotations/{quotation_id}/finalise", headers=admin_headers, session=admin_session)

# --- 6.10 Export PDF ---
resp = print_step("6.10 Export PDF", "GET", f"{BASE_URL}/quotations/{quotation_id}/export", headers=headers, session=session)
pdf_url = resp.json()["data"]["signed_url"]
print(f"   [PDF DOWNLOAD URL]: {pdf_url}")
print("="*60)
