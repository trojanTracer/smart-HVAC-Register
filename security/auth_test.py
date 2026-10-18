import secrets
import hmac
import hashlib

# ============================================================
# Simulated Device Credentials
# ============================================================

# For this standalone test, both sides already know the secret.
# Production devices will each have their own unique secret.
device_id = "device1"
device_secret = secrets.token_bytes(32)

# ============================================================
# Controller: Generate Authentication Challenge
# ============================================================

challenge = secrets.token_bytes(32)

print(f"Device requesting authentication: {device_id}")
print(f"Controller challenge: {challenge.hex()}")

# ============================================================
# ESP32: Calculate Challenge Response
# ============================================================

# Include the device identity in the authenticated message.
message = challenge + device_id.encode()

response = hmac.new(
    device_secret,
    message,
    hashlib.sha256
).digest()

print(f"Device response: {response.hex()}")

# ============================================================
# Controller: Verify Device Response
# ============================================================

expected_response = hmac.new(
    device_secret,
    message,
    hashlib.sha256
).digest()

authenticated = hmac.compare_digest(
    response,
    expected_response
)

if authenticated:
    print("Authentication successful!")
else:
    print("Authentication failed!")

# ============================================================
# Simulate an Unauthorized Device
# ============================================================

attacker_secret = secrets.token_bytes(32)

attacker_response = hmac.new(
    attacker_secret,
    message,
    hashlib.sha256
).digest()

attacker_authenticated = hmac.compare_digest(
    attacker_response,
    expected_response
)

if attacker_authenticated:
    print("Unauthorized device accepted!")
else:
    print("Unauthorized device rejected!")
