import json
import secrets
import os
from pathlib import Path

# Store credentials alongside this script
SECRETS_FILE = Path(__file__).with_name("device_secrets.json")

# Devices used in our HVAC simulation
DEVICES = ["device1", "device2", "device3"]


def main():
    # Do not overwrite existing credentials
    if SECRETS_FILE.exists():
        print("Device credentials already exist.")
        return

    # Generate a unique 256-bit secret for each device
    device_secrets = {
        device_id: secrets.token_hex(32)
        for device_id in DEVICES
    }

    # Create file with owner-only permissions
    fd = os.open(
        SECRETS_FILE,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600
    )

    with os.fdopen(fd, "w") as file:
        json.dump(device_secrets, file, indent=4)

    print("Device credentials generated successfully.")
    print(f"Registered devices: {', '.join(DEVICES)}")


if __name__ == "__main__":
    main()
