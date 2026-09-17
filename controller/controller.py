import paho.mqtt.client as mqtt
from flask import Flask, render_template, jsonify


BROKER = "broker.hivemq.com"
PORT = 1883
TEMPERATURE_TOPIC = "hvac/+/temperature"
COMMAND_TOPIC = "hvac/{zone_id}/register_state"


SETPOINT = 72.0
DEADBAND = 2.0
MODE = "COOLING"


zones = {}


app = Flask(__name__)


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"Connected to MQTT broker: {reason_code}")

    client.subscribe(TEMPERATURE_TOPIC)
    print(f"Subscribed to {TEMPERATURE_TOPIC}")


def on_message(client, userdata, message):
    topic_parts = message.topic.split("/");

    zone_id = topic_parts[1];
    temperature = float(message.payload.decode())

    if zone_id not in zones:
        zones[zone_id] = {
            "temperature": None,
            "register_state": "CLOSED"
        }
        print(f"Discovered new zone: {zone_id}")

    zones[zone_id]["temperature"] = temperature

    print(f"{zone_id}: temperature: {temperature:.2f}°F")


    upper_threshold = SETPOINT + DEADBAND
    lower_threshold = SETPOINT - DEADBAND

    COMMAND_TOPIC = f"hvac/{zone_id}/register_state"

    if MODE == "COOLING":
        if (
            temperature >= upper_threshold
            and zones[zone_id]["register_state"] == "CLOSED"
        ):
            client.publish(COMMAND_TOPIC, "OPEN")
            zones[zone_id]["register_state"] = "OPEN"

            print(f"{zone_id} register command: OPEN")

        elif (
            temperature <= lower_threshold
            and zones[zone_id]["register_state"] == "OPEN"
        ):
            client.publish(COMMAND_TOPIC, "CLOSED")
            zones[zone_id]["register_state"] = "CLOSED"

            print(f"{zone_id} register command: CLOSED")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

print("Connecting to MQTT broker...")

client.connect(BROKER, PORT, 60)

client.loop_start()

@app.route("/")
def dashboard():
    return render_template(
        "dashboard.html",
        zones = zones,
        mode = MODE,
        setpoint = SETPOINT
    )

@app.route("/api/status")
def api_status():
    return jsonify({
        "mode": MODE,
        "setpoint": SETPOINT,
        "zones": zones
    })


app.run(host="0.0.0.0", port = 8080, debug = False)