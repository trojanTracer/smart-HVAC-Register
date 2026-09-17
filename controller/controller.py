import paho.mqtt.client as mqtt
from flask import Flask, render_template, jsonify, request
import time


# ==============================================================
# MQTT Configuration 
# ==============================================================
BROKER = "broker.hivemq.com"
PORT = 1883
TEMPERATURE_TOPIC = "hvac/+/temperature"
COMMAND_TOPIC = "hvac/{zone_id}/register_state"


# ==============================================================
# Default HVAC Configuration 
# ==============================================================
DEFAULT_SETPOINT = 72.0
DEADBAND = 2.0
MODE = "HEATING"


# A zone is considered offline if no temperature update is
# received within this number of seconds
ZONE_TIMEOUT = 10


# ============================================================
# Application State
# ============================================================
# Stores the current state of each discovered HVAC zone.
# Zones are added automatically when their first temperature
# message is received.
zones = {}

app = Flask(__name__)


# ============================================================
# MQTT Callbacks
# ============================================================
def on_connect(client, userdata, flags, reason_code, properties):
    """Subscribe to zone temperature updates after connecting to MQTT."""

    print(f"Connected to MQTT broker: {reason_code}")

    client.subscribe(TEMPERATURE_TOPIC)
    print(f"Subscribed to {TEMPERATURE_TOPIC}")


def on_message(client, userdata, message):
    """Process temperature updates and control the zone register."""


    # Extract the zone ID from a topic such as:
    # hvac/zone1/temperature
    topic_parts = message.topic.split("/");
    zone_id = topic_parts[1];

    temperature = float(message.payload.decode())


    # Automatically register a zone when it publishes for the first time
    if zone_id not in zones:
        zones[zone_id] = {
            "temperature": None,
            "setpoint": DEFAULT_SETPOINT,
            "register_state": "CLOSED",
            "last_seen": time.time()
        }
        print(f"Discovered new zone: {zone_id}")


    # Store the latest temperature and update the connectivity timestamp
    zones[zone_id]["temperature"] = temperature
    zones[zone_id]["last_seen"] = time.time()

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

            print(f"{zone_id} register command: OPEN")
            print(f"Publish result: {result.rc}")

        elif (
            temperature <= lower_threshold
            and zones[zone_id]["register_state"] == "OPEN"
        ):
            client.publish(command_topic, "CLOSED")
            zones[zone_id]["register_state"] = "CLOSED"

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

            print(f"{zone_id} register command: OPEN")
            print(f"Publish result: {result.rc}")

        elif (
            temperature >= upper_threshold
            and zones[zone_id]["register_state"] == "OPEN"
        ):
            client.publish(command_topic, "CLOSED")
            zones[zone_id]["register_state"] = "CLOSED"

            print(f"{zone_id} register command: CLOSED")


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
# Dashboard Routes
# ============================================================
@app.route("/")
def dashboard():
    return render_template(
        "dashboard.html",
        zones = zones,
        mode = MODE,
    )

@app.route("/api/status")
def status():
    current_time = time.time()

    status_zones = {}

    for zone_id, zone in zones.items():
        status_zones[zone_id] = {
            **zone,
            "online": (current_time - zone["last_seen"]) < ZONE_TIMEOUT
        }

    return jsonify({
        "mode": MODE,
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