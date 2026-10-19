
import json
import hmac
import hashlib
import secrets
from pathlib import Path

# ============================================================
# Device Credential Registry
# ============================================================

SECRETS_FILE = Path(__file__).with_name("device_secrets.json")


def load_device_secrets():
    with open(SECRETS_FILE, "r") as file:
        return json.load(file)


# ============================================================
# Device Authentication
# ============================================================

def authenticate_device(device_id, device_secret, registry):

    # Reject devices not in the trusted registry
    if device_id not in registry:
        return False

    # Controller generates a fresh challenge
    challenge = secrets.token_bytes(32)

    # Simulated ESP32 calculates its response
    message = challenge + device_id.encode()

    response = hmac.new(
        device_secret,
        message,
        hashlib.sha256
    ).digest()

    # Controller retrieves its trusted secret
    trusted_secret = bytes.fromhex(registry[device_id])

    # Controller independently calculates the expected response
    expected_response = hmac.new(
        trusted_secret,
        message,
        hashlib.sha256
    ).digest()

    return hmac.compare_digest(response, expected_response)


# ============================================================
# Authentication Tests
# ============================================================

def main():

    registry = load_device_secrets()

    print("=== Smart HVAC Device Authentication ===")

    # Test 1: All registered devices authenticate successfully
    for device_id in ["device1", "device2", "device3"]:

        device_secret = bytes.fromhex(registry[device_id])

        result = authenticate_device(
            device_id,
            device_secret,
            registry
        )

        print(f"{device_id}: {'PASS' if result else 'FAIL'}")

    # Test 2: Unknown device
    unknown_secret = secrets.token_bytes(32)

    result = authenticate_device(
        "device99",
        unknown_secret,
        registry
    )

    print(f"Unknown device rejected: {not result}")

    # Test 3: Registered device with incorrect secret
    incorrect_secret = secrets.token_bytes(32)

    result = authenticate_device(
        "device1",
        incorrect_secret,
        registry
    )

    print(f"Incorrect secret rejected: {not result}")


if __name__ == "__main__":
    main()
