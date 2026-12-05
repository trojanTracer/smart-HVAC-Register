import paho.mqtt.client as mqtt
from flask import Flask, render_template, jsonify, request
import time
import json
import os
import re
import math
from threading import RLock
from functools import wraps


ASSIGNMENTS_FILE = "device_assignments.json"
LABELS_FILE = "zone_labels.json"


# ==============================================================
# MQTT Configuration 
# ==============================================================

BROKER = "localhost"
PORT = 8883
CA_CERT = "/etc/mosquitto/certs/ca.crt"
MQTT_USERNAME = "hvac-controller"
MQTT_PASSWORD = os.environ["HVAC_MQTT_PASSWORD"]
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

# Zone operating mode bitmaps (NORMAL is implicit).
priority_zones = 0b00000000
eco_zones = 0b00000000



# ==============================================================
# Default HVAC Configuration 
# ==============================================================

DEFAULT_SETPOINT = 72.0
DEADBAND = 2.0
MODE = "HEATING"


# A zone is considered offline if no temperature update is
# received within this number of seconds
ZONE_TIMEOUT = 100


# ============================================================
# Application State
# ============================================================
# Stores the current state of each discovered HVAC zone.
# Zones are added automatically when their first temperature
# message is received.
zones = {}
zone_labels = {}
state_lock = RLock()
pending_devices = {}
denied_devices = set()
MAX_PENDING = 32
hvac_active = False


def synchronized(func):
    """Serialize access to shared MQTT and Flask state."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        with state_lock:
            return func(*args, **kwargs)
    return wrapper

# Maps physical device IDs to logical zone IDs.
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
        with open(temporary_path := ASSIGNMENTS_FILE + ".tmp", "w") as file:
            json.dump(device_assignments, file, indent=4)
        os.replace(temporary_path, ASSIGNMENTS_FILE)

        print("Device assignments saved.")
        return True

    except OSError as error:
        print(f"Failed to save device assignments: {error}")
        return False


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
            if not save_device_assignments():
                del device_assignments[device_id]
                del zone_labels[zone_id]
                return None
            save_zone_labels()

            return zone_id

    return None


# ============================================================
# MQTT Callbacks
# ============================================================
def on_connect(client, userdata, flags, reason_code, properties):
    """Subscribe to zone temperature updates after connecting to MQTT."""

    print(f"Connected to MQTT broker: {reason_code}")

    client.subscribe("hvac/discovery")
    print("Subscribed to: hvac/discovery")

    client.subscribe(TEMPERATURE_TOPIC)
    print(f"Subscribed to {TEMPERATURE_TOPIC}")


@synchronized
def on_message(client, userdata, message):
    """Process temperature updates and control the zone register."""
    global registered_zones


    # A new zone is being discovered
    if message.topic == "hvac/discovery":
        try:
            device_id = message.payload.decode().strip()
        except UnicodeDecodeError:
            return
        if not re.fullmatch(r"[A-Za-z0-9_:-]{1,64}", device_id):
            return
        if device_id in denied_devices:
            return
        if device_id not in device_assignments:
            if device_id not in pending_devices and len(pending_devices) < MAX_PENDING:
                pending_devices[device_id] = time.time()
                print(f"Pending enrollment: {device_id}")
            return

        print(f"Device discovery request: {device_id}")

        assigned_zone = assign_zone(device_id)

        if assigned_zone is None:
            print(f"Assignment rejected for {device_id}: no zones available")
            return

        assignment_topic = f"hvac/assignment/{device_id}"

        client.publish(
            assignment_topic,
            assigned_zone
        )

        print(f"Assigned {device_id} -> {assigned_zone}")
        return


    # Extract the zone ID from a topic such as:
    # hvac/zone1/temperature
    topic_parts = message.topic.split("/");
    zone_id = topic_parts[1];

    if zone_id not in device_assignments.values():
        print(f"Rejected temperature from unassigned zone: {zone_id}")
        return
    try:
        temperature = float(message.payload.decode())
    except (ValueError, UnicodeDecodeError):
        return
    if not math.isfinite(temperature):
        return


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
            "operating_mode": "NORMAL",
            "register_state": "CLOSED",
            "register_override": "AUTO",
            "register_sync_needed": True,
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


    evaluate_zone(zone_id)


# ============================================================
# Zone Control Evaluation
# ============================================================
@synchronized
def evaluate_zone(zone_id):
    """Evaluate an online zone using its latest known temperature."""
    zone = zones.get(zone_id)
    if zone is None or zone["temperature"] is None:
        return
    if time.time() - zone["last_seen"] >= ZONE_TIMEOUT:
        return

    temperature = zone["temperature"]
    upper = zone["setpoint"] + DEADBAND
    lower = zone["setpoint"] - DEADBAND
    override = zone["register_override"]
    requesting = bool(zone_requests & (1 << zone["bit"]))

    if override == "COMFORT_HOLD":
        hold_temperature = zone.get("hold_temperature", temperature)
        expired = (zone.get("hold_mode") != MODE or
                   zone.get("hold_setpoint") != zone["setpoint"] or
                   (MODE == "HEATING" and temperature <= hold_temperature - DEADBAND) or
                   (MODE == "COOLING" and temperature >= hold_temperature + DEADBAND))
        if expired:
            zone["register_override"] = override = "AUTO"

    if override == "FORCE_OPEN":
        desired, requesting = "OPEN", False
    elif override in ("FORCE_CLOSED", "COMFORT_HOLD"):
        desired, requesting = "CLOSED", False
    else:
        if MODE == "COOLING":
            if temperature >= upper:
                requesting = True
            elif temperature <= lower:
                requesting = False
        elif MODE == "HEATING":
            if temperature <= lower:
                requesting = True
            elif temperature >= upper:
                requesting = False
        desired = "OPEN" if requesting else "CLOSED"

    if desired != zone["register_state"] or zone["register_sync_needed"]:
        result = client.publish(COMMAND_TOPIC.format(zone_id=zone_id), desired)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            print(f"{zone_id}: register publish failed: {result.rc}")
            return False
        zone["register_state"] = desired
        zone["register_sync_needed"] = False
        print(f"{zone_id} register command: {desired}")

    set_zone_request(zone_id, requesting)
    return True


@synchronized
def evaluate_all_zones():
    """Reevaluate all zones after a system-wide configuration change."""
    remove_offline_zones()
    for zone_id in zones:
        evaluate_zone(zone_id)


# ============================================================
# HVAC Demand Management
# ============================================================

@synchronized
def hvac_demand_required():
    """Evaluate HVAC activation and continued operation."""
    global hvac_active

    active_requests = zone_requests & registered_zones
    excluded = 0
    for zone in zones.values():
        if zone["register_override"] in ("FORCE_OPEN", "FORCE_CLOSED"):
            excluded |= 1 << zone["bit"]
    normal_zones = registered_zones & ~(priority_zones | eco_zones | excluded)

    # Continue conditioning until all online requests are satisfied.
    if hvac_active:
        hvac_active = active_requests != 0
        return hvac_active

    # Priority requests bypass majority arbitration.
    if active_requests & priority_zones:
        hvac_active = True
        return hvac_active

    # Majority arbitration for initial HVAC activation.
    normal_count = normal_zones.bit_count()
    normal_requests = (active_requests & normal_zones).bit_count()

    hvac_active = (
        normal_count > 0
        and normal_requests * 2 > normal_count
    )

    return hvac_active


# ============================================================
# Zone Request Bitmap Management
# ============================================================

@synchronized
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

client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)

client.on_connect = on_connect
client.on_message = on_message

# ============================================================
# Offline Zone Management
# ============================================================

@synchronized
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
        zone["register_sync_needed"] = True
        zone["register_override"] = "AUTO"

    # Reevaluate HVAC demand after removing offline zones.
    hvac_demand_required()


# ============================================================
# Dashboard Routes
# ============================================================
@app.route("/")
@synchronized
def dashboard():
    return render_template(
        "dashboard.html",
        zones = zones,
        mode = MODE,
        zone_labels = zone_labels,
    )

@app.route("/api/status")
@synchronized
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
    "deadband": DEADBAND,

    # Number of zones currently registered with the controller
    "connected_zones": registered_zones.bit_count(),

    # Whether the current zone requests require HVAC operation
    "hvac_demand": hvac_demand_required(),

    "pending_devices": list(pending_devices),
    "zones": status_zones
    })

@app.route("/api/enrollment", methods=["GET", "POST"])
@synchronized
def enrollment():
    if request.method == "GET":
        return jsonify({"pending_devices": list(pending_devices)})
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request"}), 400
    device_id = data.get("device_id")
    action = data.get("action")
    if not isinstance(device_id, str) or action not in ("accept", "deny"):
        return jsonify({"error": "Invalid enrollment decision"}), 400
    if device_id not in pending_devices:
        return jsonify({"error": "Device is no longer pending"}), 404
    if action == "deny":
        denied_devices.add(device_id)
        del pending_devices[device_id]
        return jsonify({"success": True})
    zone_id = assign_zone(device_id)
    if zone_id is None:
        return jsonify({"error": "No available zone or assignment could not be saved"}), 409
    del pending_devices[device_id]
    result = client.publish(f"hvac/assignment/{device_id}", zone_id)
    print(f"Approved {device_id} -> {zone_id}; publish result: {result.rc}")
    return jsonify({"success": True, "zone": zone_id})


@app.route("/api/zones/<zone_id>/setpoint/<action>", methods=["POST"])
@synchronized
def change_setpoint(zone_id, action):

    if zone_id not in zones:
        return jsonify({"error": "Zone not found"}), 404

    if action == "increase":
        zones[zone_id]["setpoint"] += 1.0

    elif action == "decrease":
        zones[zone_id]["setpoint"] -= 1.0

    else:
        return jsonify({"error": "Invalid action"}), 400

    remove_offline_zones()
    evaluate_zone(zone_id)

    return jsonify({
        "zone": zone_id,
        "setpoint": zones[zone_id]["setpoint"]
    })

@app.route("/api/zones/<zone_id>/label", methods=["POST"])
@synchronized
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

@app.route("/api/zones/<zone_id>/mode", methods=["POST"])
@synchronized
def change_zone_mode(zone_id):
    global priority_zones, eco_zones

    if zone_id not in zones:
        return jsonify({"error": "Zone not found"}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("mode"), str):
        return jsonify({"error": "A mode string is required"}), 400

    new_mode = data["mode"].strip().upper()
    if new_mode not in ("NORMAL", "PRIORITY", "ECO"):
        return jsonify({"error": "Invalid zone operating mode"}), 400

    mask = 1 << zones[zone_id]["bit"]
    priority_zones &= ~mask
    eco_zones &= ~mask

    if new_mode == "PRIORITY":
        priority_zones |= mask
    elif new_mode == "ECO":
        eco_zones |= mask

    zones[zone_id]["operating_mode"] = new_mode
    remove_offline_zones()
    demand = hvac_demand_required()
    print(f"{zone_id} operating mode changed to {new_mode}")
    print(f"HVAC demand: {'ON' if demand else 'OFF'}")

    return jsonify({
        "zone": zone_id,
        "operating_mode": new_mode,
        "hvac_demand": demand
    })


@app.route("/api/zones/<zone_id>/override", methods=["POST"])
@synchronized
def change_register_override(zone_id):
    remove_offline_zones()
    zone = zones.get(zone_id)
    if zone is None:
        return jsonify({"error": "Zone not found"}), 404
    if time.time() - zone["last_seen"] >= ZONE_TIMEOUT:
        return jsonify({"error": "Zone is offline"}), 409
    data = request.get_json(silent=True)
    override = data.get("override") if isinstance(data, dict) else None
    if override not in ("AUTO", "FORCE_OPEN", "FORCE_CLOSED", "COMFORT_HOLD"):
        return jsonify({"error": "Invalid register override"}), 400
    if override == "COMFORT_HOLD":
        temperature = zone["temperature"]
        if not ((MODE == "HEATING" and temperature < zone["setpoint"] + DEADBAND) or
                (MODE == "COOLING" and temperature > zone["setpoint"] - DEADBAND)):
            return jsonify({"error": "Zone is already thermally satisfied"}), 409
    previous = zone.copy()
    if override == "COMFORT_HOLD":
        zone["hold_temperature"] = zone["temperature"]
        zone["hold_mode"] = MODE
        zone["hold_setpoint"] = zone["setpoint"]
    zone["register_override"] = override
    if not evaluate_zone(zone_id):
        zone.update(previous)
        return jsonify({"error": "Register command could not be published"}), 503
    return jsonify({"success": True, "register_override": zone["register_override"],
                    "register_state": zone["register_state"], "hvac_demand": hvac_demand_required()})


@app.route("/api/mode", methods=["POST"])
@synchronized
def set_mode():
    global MODE

    data = request.get_json()
    new_mode = data.get("mode", "").upper()

    if new_mode not in ["COOLING", "HEATING"]:
        return jsonify({"error": "Invalid mode"}), 400

    MODE = new_mode
    evaluate_all_zones()

    print(f"HVAC mode changed to {MODE}")

    return jsonify({
        "success": True,
        "mode": MODE
    })

# ============================================================
# Start Web Server
# ============================================================
print("Connecting to MQTT broker...")

client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
client.tls_set(ca_certs=CA_CERT)
client.connect(BROKER, PORT, 60)

client.loop_start()


app.run(host="0.0.0.0", port = 8080, debug = False)