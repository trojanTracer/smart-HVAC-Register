import paho.mqtt.client as mqtt
from flask import Flask, render_template, jsonify, request
from pathlib import Path
import time
import json
import os
import hmac
import hashlib
import secrets


ASSIGNMENTS_FILE = "device_assignments.json"
LABELS_FILE = "zone_labels.json"

SECRETS_FILE = Path(__file__).resolve().parent.parent / "security" / "device_secrets.json"
CHALLENGE_TIMEOUT = 30

# ==============================================================
# MQTT Configuration 
# ==============================================================
BROKER = "broker.hivemq.com"
PORT = 1883
TEMPERATURE_TOPIC = "hvac/+/temperature"
COMMAND_TOPIC = "hvac/{zone_id}/register_state"


# ============================================================
# Controller Zone Capacity
# ============================================================
# Maximum number of zones supported by the controller.
# Each zone occupies one bit in the 8-bit zone state bitmaps.
MAX_ZONES = 8

# Tracks which zone positions have been assigned.
# 1 = registered, 0 = unregistered
registered_zones = 0b00000000

# Tracks which registered zones are currently requesting conditioned air.
# 1 = requesting air, 0 = not requesting air
zone_requests = 0b00000000



# ==============================================================
# Default HVAC Configuration 
# ==============================================================
DEFAULT_SETPOINT = 72.0
DEADBAND = 2.0
MODE = "HEATING"


# A zone is considered offline if no temperature update is
# received within this number of seconds
ZONE_TIMEOUT = 75


# ============================================================
# Application State
# ============================================================
# Stores the current state of each discovered HVAC zone.
# Zones are added automatically when their first temperature
# message is received.
zones = {}
zone_labels = {}
pending_challenges = {}
authenticated_devices = set()

# Maps physical device IDs to logical zone IDs.
def load_device_secrets():
    try:
        with open(SECRETS_FILE, "r") as file:
            credentials = json.load(file)

        if not isinstance(credentials, dict):
            raise ValueError("Invalid credentials format")

        for device_id, secret in credentials.items():
            if (
                not isinstance(device_id, str)
                or not isinstance(secret, str)
                or len(secret) != 64
            ):
                raise ValueError("Invalid device credential")

            bytes.fromhex(secret)

        print(f"Loaded credentials for {len(credentials)} devices.")
        return credentials

    except (OSError, ValueError) as error:
        raise RuntimeError(
            f"Unable to load device credentials: {error}"
        ) from error

def load_device_assignments():
    if not os.path.exists(ASSIGNMENTS_FILE):
        print("No saved device assignments found.")
        return {}

    try:
        with open(ASSIGNMENTS_FILE, "r") as file:
            assignments = json.load(file)

        print(f"Loaded device assignments: {assignments}")
        return assignments

    except (json.JSONDecodeError, OSError) as error:
        print(f"Failed to load device assignments: {error}")
        return {}

def save_device_assignments():
    try:
        with open(ASSIGNMENTS_FILE, "w") as file:
            json.dump(device_assignments, file, indent=4)

        print("Device assignments saved.")

    except OSError as error:
        print(f"Failed to save device assignments: {error}")


def load_zone_labels():
    if not os.path.exists(LABELS_FILE):
        print("No saved zone labels found.")
        return {}

    try:
        with open(LABELS_FILE, "r") as file:
            labels = json.load(file)

        print(f"Loaded zone labels: {labels}")
        return labels

    except (json.JSONDecodeError, OSError) as error:
        print(f"Failed to load zone labels: {error}")
        return {}


def save_zone_labels():
    try:
        with open(LABELS_FILE, "w") as file:
            json.dump(zone_labels, file, indent=4)

        print("Zone labels saved.")

    except OSError as error:
        print(f"Failed to save zone labels: {error}")


device_secrets = load_device_secrets()
device_assignments = load_device_assignments()
zone_labels = load_zone_labels()
app = Flask(__name__)

# ============================================================
# Dynamically allocate a device to a zone number
# ============================================================
def assign_zone(device_id):
    # Return an existing assignment.
    if device_id in device_assignments:
        zone_id = device_assignments[device_id]

        # Create a default label if this zone does not have one
        if zone_id not in zone_labels:
            zone_labels[zone_id] = zone_id.capitalize()
            save_zone_labels()

        return zone_id

    used_zones = set(device_assignments.values())

    # Find the first available zone.
    for zone_number in range(1, MAX_ZONES + 1):
        zone_id = f"zone{zone_number}"

        if zone_id not in used_zones:
            device_assignments[device_id] = zone_id

            # Give newly discovered zones a default label
            zone_labels[zone_id] = zone_id.capitalize()

            # Save the new zone assignments
            save_device_assignments()
            save_zone_labels()

            return zone_id

    return None


# ============================================================
# Device Authentication
# ============================================================
def create_challenge(device_id):
    if device_id not in device_secrets:
        print(f"Authentication rejected: unknown device {device_id}")
        return None

    if device_id in pending_challenges:
        print(f"Challenge already pending for {device_id}")
        return None

    challenge = secrets.token_hex(32)

    pending_challenges[device_id] = {
        "challenge": challenge,
        "expires": time.monotonic() + CHALLENGE_TIMEOUT
    }

    return challenge


def verify_device(device_id, response):
    pending = pending_challenges.pop(device_id, None)

    if pending is None:
        print(f"Authentication rejected: no challenge for {device_id}")
        return False

    if time.monotonic() > pending["expires"]:
        print(f"Authentication rejected: expired challenge for {device_id}")
        return False

    secret = device_secrets.get(device_id)

    if secret is None:
        return False

    expected = hmac.new(
        bytes.fromhex(secret),
        pending["challenge"].encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected, response):
        print(f"Authentication failed for {device_id}")
        return False

    authenticated_devices.add(device_id)

    print(f"Authentication successful for {device_id}")
    return True


# ============================================================
# MQTT Callbacks
# ============================================================
def on_connect(client, userdata, flags, reason_code, properties):
    """Subscribe to device authentication and temperature topics."""

    print(f"Connected to MQTT broker: {reason_code}")

    client.subscribe("hvac/discovery")
    client.subscribe("hvac/auth/response/+")
    client.subscribe(TEMPERATURE_TOPIC)

    print("Subscribed to device discovery, authentication, and temperatures")


def on_message(client, userdata, message):
    """Process temperature updates and control the zone register."""
    global registered_zones


    # A new zone is being discovered
    # A device is requesting registration
    if message.topic == "hvac/discovery":
        device_id = message.payload.decode()

        print(f"Device discovery request: {device_id}")

        challenge = create_challenge(device_id)

        if challenge is None:
            return

        challenge_topic = f"hvac/auth/challenge/{device_id}"

        client.publish(challenge_topic, challenge)

        print(f"Authentication challenge sent to {device_id}")
        return


    # A device is responding to an authentication challenge
    if message.topic.startswith("hvac/auth/response/"):
        device_id = message.topic.split("/")[-1]
        response = message.payload.decode()

        if not verify_device(device_id, response):
            print(f"Device registration denied: {device_id}")
            return

        assigned_zone = assign_zone(device_id)

        if assigned_zone is None:
            print(f"No available zones for {device_id}")
            return

        assignment_topic = f"hvac/assignment/{device_id}"

        client.publish(assignment_topic, assigned_zone)

        print(f"Authenticated and assigned {device_id} -> {assigned_zone}")
        return


    # Extract the zone ID from a topic such as:
    # hvac/zone1/temperature
    topic_parts = message.topic.split("/");
    zone_id = topic_parts[1];


    # Only accept temperatures for zones belonging
    # to devices authenticated during this session.
    authorized_zones = {
        device_assignments[device_id]
        for device_id in authenticated_devices
        if device_id in device_assignments
    }

    if zone_id not in authorized_zones:
        print(f"Rejected temperature from unauthorized zone: {zone_id}")
        return


    temperature = float(message.payload.decode())


    # Automatically register a zone when it publishes for the first time    
    if zone_id not in zones:

        # Check if zone capacity has been reached
        if len(zones) >= MAX_ZONES:
            print(f"Cannot register {zone_id}: maximum zone capacity reached")
            return

        zone_bit = len(zones)

        zones[zone_id] = {
            "temperature": None,
            "setpoint": DEFAULT_SETPOINT,
            "register_state": "CLOSED",
            "last_seen": time.time(),
            "bit": zone_bit
        }

        registered_zones |= (1 << zone_bit)

        print(f"Discovered new zone: {zone_id}")
        print(f"{zone_id} assigned to bit {zone_bit}")
        print(f"Registered zones: {registered_zones:08b}")


    # Store the latest temperature and update the connectivity timestamp
    zones[zone_id]["temperature"] = temperature
    zones[zone_id]["last_seen"] = time.time()

    # Ensure the zone is marked as active when communication is received
    zone_bit = zones[zone_id]["bit"]
    registered_zones |= (1 << zone_bit)

    print(f"{zone_id}: temperature: {temperature:.2f}°F")


    # Calculate the upper and lower limits of the deadband
    zone_setpoint = zones[zone_id]["setpoint"]

    upper_threshold = zone_setpoint + DEADBAND
    lower_threshold = zone_setpoint - DEADBAND

    command_topic = COMMAND_TOPIC.format(zone_id=zone_id)


    # --------------------------------------------------------------
    # Cooling Control
    # 
    # Open the register when the zone becomes too warm
    # Close the register when the zone becomes sufficiently cool
    # --------------------------------------------------------------
    if MODE == "COOLING":
        if (
            temperature >= upper_threshold
            and zones[zone_id]["register_state"] == "CLOSED"
        ):
            result = client.publish(command_topic, "OPEN")
            zones[zone_id]["register_state"] = "OPEN"

            # Mark the zone as requesting conditioned air
            set_zone_request(zone_id, True)

            print(f"{zone_id} register command: OPEN")
            print(f"Publish result: {result.rc}")

        elif (
            temperature <= lower_threshold
            and zones[zone_id]["register_state"] == "OPEN"
        ):
            client.publish(command_topic, "CLOSED")
            zones[zone_id]["register_state"] = "CLOSED"

            # Clear the zone's conditioned air request
            set_zone_request(zone_id, False)

            print(f"{zone_id} register command: CLOSED")


    # --------------------------------------------------------------
    # Heating Control
    # 
    # Open the register when the zone becomes too cold
    # Close the register when the zone becomes sufficiently warm
    # --------------------------------------------------------------
    elif MODE == "HEATING":
        if (
            temperature <= lower_threshold
            and zones[zone_id]["register_state"] == "CLOSED"
        ):
            result = client.publish(command_topic, "OPEN")
            zones[zone_id]["register_state"] = "OPEN"

            # Mark the zone as requesting conditioned air
            set_zone_request(zone_id, True)

            print(f"{zone_id} register command: OPEN")
            print(f"Publish result: {result.rc}")

        elif (
            temperature >= upper_threshold
            and zones[zone_id]["register_state"] == "OPEN"
        ):
            client.publish(command_topic, "CLOSED")
            zones[zone_id]["register_state"] = "CLOSED"

            # Clear the zone's conditioned air request
            set_zone_request(zone_id, False)

            print(f"{zone_id} register command: CLOSED")


# ============================================================
# HVAC Demand Management
# ============================================================

def hvac_demand_required():
    """Determine whether enough zones are requesting conditioned air
    to activate the HVAC system.

    The HVAC system is requested when more than half of all
    registered zones are requesting conditioned air."""

    # Count the number of registered zones and active air requests
    registered_count = registered_zones.bit_count()
    request_count = zone_requests.bit_count()

    # Temporary debugging output
    print(f"Registered bitmap: {registered_zones:08b}")
    print(f"Request bitmap:    {zone_requests:08b}")
    print(f"Registered count: {registered_count}")
    print(f"Request count: {request_count}")

    # Prevent HVAC operation when no zones are registered
    if registered_count == 0:
        return False

    # HVAC demand requires more than half of registered zones
    return request_count * 2 > registered_count


# ============================================================
# Zone Request Bitmap Management
# ============================================================

def set_zone_request(zone_id, requesting):
    """Update the request bitmap for a zone.

    Each registered zone is assigned one bit in zone_requests.
    A bit value of 1 means the zone is requesting conditioned air.
    A bit value of 0 means the zone is not requesting conditioned air."""

    global zone_requests

    # Retrieve the bit position assigned to this zone
    zone_bit = zones[zone_id]["bit"]

    if requesting:
        # Set the zone's bit to 1 to indicate a request for conditioned air
        zone_requests |= (1 << zone_bit)
    else:
        # Clear the zone's bit to 0 because conditioned air is not needed
        zone_requests &= ~(1 << zone_bit)

    # Display all eight zone request bits for debugging
    print(f"Zone requests: {zone_requests:08b}")

    # Evaluate whether total zone demand requires HVAC operation
    if hvac_demand_required():
        print("HVAC demand: ON")
    else:
        print("HVAC demand: OFF")


# ============================================================
# MQTT Client Setup
# ============================================================
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

print("Connecting to MQTT broker...")

client.connect(BROKER, PORT, 60)

client.loop_start()


# ============================================================
# Offline Zone Management
# ============================================================

def remove_offline_zones():
    """Remove zones that have stopped communicating with the controller.

    When a zone exceeds ZONE_TIMEOUT, its registration and request
    bits are cleared so it no longer affects HVAC demand calculations."""

    global registered_zones
    global zone_requests

    current_time = time.time()

    for zone_id, zone in zones.items():

        # Skip zones that are still communicating normally
        if current_time - zone["last_seen"] < ZONE_TIMEOUT:
            continue

        zone_bit = zone["bit"]

        # Clear the zone from the registered-zone bitmap
        registered_zones &= ~(1 << zone_bit)

        # Clear any outstanding conditioned-air request
        zone_requests &= ~(1 << zone_bit)

        # Reset the stored register state so the controller can
        # reevaluate the zone when communication resumes
        zone["register_state"] = "CLOSED"


# ============================================================
# Dashboard Routes
# ============================================================
@app.route("/")
def dashboard():
    return render_template(
        "dashboard.html",
        zones = zones,
        mode = MODE,
        zone_labels = zone_labels,
    )

@app.route("/api/status")
def status():

    # Remove timed-out zones from the active zone bitmap
    remove_offline_zones()

    current_time = time.time()

    status_zones = {}

    for zone_id, zone in zones.items():
        status_zones[zone_id] = {
            **zone,
            "label": zone_labels.get(zone_id, zone_id.capitalize()),
            "online": (current_time - zone["last_seen"]) < ZONE_TIMEOUT
        }

    return jsonify({
    "mode": MODE,

    # Number of zones currently registered with the controller
    "connected_zones": registered_zones.bit_count(),

    # Whether the current zone requests require HVAC operation
    "hvac_demand": hvac_demand_required(),

    "zones": status_zones
    })

@app.route("/api/zones/<zone_id>/setpoint/<action>", methods=["POST"])
def change_setpoint(zone_id, action):

    if zone_id not in zones:
        return jsonify({"error": "Zone not found"}), 404

    if action == "increase":
        zones[zone_id]["setpoint"] += 1.0

    elif action == "decrease":
        zones[zone_id]["setpoint"] -= 1.0

    else:
        return jsonify({"error": "Invalid action"}), 400

    return jsonify({
        "zone": zone_id,
        "setpoint": zones[zone_id]["setpoint"]
    })

@app.route("/api/zones/<zone_id>/label", methods=["POST"])
def change_zone_label(zone_id):

    if zone_id not in zones:
        return jsonify({"error": "Zone not found"}), 404

    data = request.get_json()
    new_label = data.get("label", "").strip()

    if not new_label:
        return jsonify({"error": "Label cannot be empty"}), 400

    if len(new_label) > 30:
        return jsonify({"error": "Label is too long"}), 400

    zone_labels[zone_id] = new_label
    save_zone_labels()

    print(f"{zone_id} renamed to: {new_label}")

    return jsonify({
        "success": True,
        "zone": zone_id,
        "label": new_label
    })

@app.route("/api/mode", methods=["POST"])
def set_mode():
    global MODE

    data = request.get_json()
    new_mode = data.get("mode", "").upper()

    if new_mode not in ["COOLING", "HEATING"]:
        return jsonify({"error": "Invalid mode"}), 400

    MODE = new_mode

    print(f"HVAC mode changed to {MODE}")

    return jsonify({
        "success": True,
        "mode": MODE
    })

# ============================================================
# Start Web Server
# ============================================================
app.run(host="0.0.0.0", port = 8080, debug = False)