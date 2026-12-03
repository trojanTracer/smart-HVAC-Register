#include <Arduino.h>
#include <math.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ESP32Servo.h>
#include <WiFi.h>
#include <PubSubClient.h>

// ============================================================
// Hardware Configuration
// ============================================================

#define ONE_WIRE_BUS 4
#define SERVO_PIN 18

String device_ID;  // Physical device identity
String zone_ID;    // Logical zone assigned by controller

// ============================================================
// Wi-Fi Configuration
// ============================================================

const char* WIFI_SSID = "BirdmanWifi";
const char* WIFI_PASSWORD = "Suchwater056";

WiFiClient wifiClient;

// ============================================================
// MQTT Configuration
// ============================================================

const char* MQTT_SERVER = "192.168.1.144";
const int MQTT_PORT = 1883;

const char* MQTT_USERNAME = "hvac-device";
const char* MQTT_PASSWORD = "Cookiemonster420!";

PubSubClient mqttClient(wifiClient);

String temperatureTopic;
String registerTopic;
const char* discoveryTopic = "hvac/discovery";
String assignmentTopic;
const unsigned long DISCOVERY_INTERVAL = 5000UL;
unsigned long lastDiscoveryTime = 0;

// ============================================================
// Temperature Sensor
// ============================================================

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);

// Communication settings, independent of the controller deadband.
const float PUBLISH_THRESHOLD = 1.0f;
const unsigned long PUBLISH_INTERVAL = 30000UL;
const unsigned long SENSOR_READ_INTERVAL = 1000UL;

float lastPublishedTemperature = NAN;
unsigned long lastPublishTime = 0;
unsigned long lastSensorReadTime = 0;

// ============================================================
// Register Servo
// ============================================================

Servo registerServo;

// ============================================================
// MQTT Callback
// ============================================================

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String command = "";

  // Convert the MQTT payload into a String.
  for (unsigned int i = 0; i < length; i++) {
    command += (char)payload[i];
  }

  // Build operational topics after receiving a zone assignment.
  if (String(topic) == assignmentTopic) {
    if (command.length() != 5 || !command.startsWith("zone") || command[4] < '1' || command[4] > '8') return;
    if (zone_ID != command) {
      lastPublishedTemperature = NAN;
    }
    zone_ID = command;

    Serial.print("Zone assignment received: ");
    Serial.println(zone_ID);

    // Build operational topics since there is a zone ID
    temperatureTopic = "hvac/" + zone_ID + "/temperature";
    registerTopic = "hvac/" + zone_ID + "/register_state";

    // Subscribe to this zone's register commands
    mqttClient.subscribe(registerTopic.c_str());

    Serial.println();
    Serial.print("Subscribed to: ");
    Serial.println(registerTopic);

    return;
  }

  if (zone_ID == "" || String(topic) != registerTopic) return;
  // Move the register servo based on the controller command.
  if (command == "OPEN") {
    registerServo.write(90);
    Serial.println("Register: OPEN");
  }
  else if (command == "CLOSED") {
    registerServo.write(0);
    Serial.println("Register: CLOSED");
  }
}

// ============================================================
// MQTT Connection and Reconnection
// ============================================================

void connectMQTT() {
  while (!mqttClient.connected()) {
    String clientId = "SmartHVAC-" + device_ID + "-";
    clientId += String(random(0xffff), HEX);

    Serial.println("Connecting to MQTT...");

    if (mqttClient.connect(clientId.c_str(), MQTT_USERNAME, MQTT_PASSWORD)) {
      Serial.println("MQTT Connected!");
      lastPublishedTemperature = NAN;

      // A fresh assignment is required after reconnection.
      zone_ID = "";
      temperatureTopic = "";
      registerTopic = "";

      if (mqttClient.subscribe(assignmentTopic.c_str())) {
        Serial.print("Subscribed to assignment topic: ");
        Serial.println(assignmentTopic);
      } else {
        Serial.println("ERROR: Assignment subscription failed");
      }

      lastDiscoveryTime = millis();
      if (mqttClient.publish(discoveryTopic, device_ID.c_str())) {
        Serial.print("Discovery request sent: ");
        Serial.println(device_ID);
      } else {
        Serial.println("ERROR: Discovery publish failed");
      }
    } else {
      Serial.print("MQTT connection failed, state = ");
      Serial.println(mqttClient.state());
      delay(1000);
    }
  }
}

// ============================================================
// Setup
// ============================================================

void setup() {
  Serial.begin(115200);

  // ----------------------------------------------------------
  // Wi-Fi Connection
  // ----------------------------------------------------------

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.println("Connecting to WiFi");

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.println("WiFi Connected!");

  Serial.print("IP Address: ");
  Serial.println(WiFi.localIP());

  // Get the device identity
  device_ID = WiFi.macAddress();

  Serial.print("Device ID: ");
  Serial.println(device_ID);

  // Build the device assignment topic.
  assignmentTopic = "hvac/assignment/" + device_ID;

  Serial.print("Assignment topic: ");
  Serial.println(assignmentTopic);

  // ----------------------------------------------------------
  // MQTT Connection
  // ----------------------------------------------------------

  mqttClient.setServer(MQTT_SERVER, MQTT_PORT);
  mqttClient.setCallback(mqttCallback);

  connectMQTT();

  // ----------------------------------------------------------
  // Hardware Initialization
  // ----------------------------------------------------------

  sensors.begin();

  registerServo.attach(SERVO_PIN);

  // Registers begin in the closed position.
  registerServo.write(0);
}

// ============================================================
// Main Loop
// ============================================================

void loop() {

  // Recover automatically from a lost MQTT connection.
  if (!mqttClient.connected()) {
    Serial.print("MQTT DISCONNECTED, state = ");
    Serial.println(mqttClient.state());
    connectMQTT();
  }

  // Process incoming MQTT messages.
  mqttClient.loop();

  // Do not begin normal zone operation until the
  // central controller has assigned a zone ID.
  if (zone_ID == "") {
    if (millis() - lastDiscoveryTime >= DISCOVERY_INTERVAL) {
      lastDiscoveryTime = millis();
      mqttClient.subscribe(assignmentTopic.c_str());
      mqttClient.publish(discoveryTopic, device_ID.c_str());
      Serial.println("Waiting for enrollment approval...");
    }
    delay(100);
    return;
  }

  // ----------------------------------------------------------
  // Temperature Reading and Publishing
  // ----------------------------------------------------------

  unsigned long now = millis();
  if (now - lastSensorReadTime < SENSOR_READ_INTERVAL) {
    return;
  }
  lastSensorReadTime = now;

  sensors.requestTemperatures();
  float temperatureF = sensors.getTempFByIndex(0);

  // Reject disconnected sensors and readings outside the DS18B20 range.
  if (!isfinite(temperatureF) || temperatureF < -67.0f || temperatureF > 257.0f) {
    Serial.println("ERROR: Invalid temperature reading");
    return;
  }

  now = millis();
  bool firstReading = isnan(lastPublishedTemperature);
  bool temperatureChanged = !firstReading &&
      fabsf(temperatureF - lastPublishedTemperature) >= PUBLISH_THRESHOLD;
  bool timerExpired = now - lastPublishTime >= PUBLISH_INTERVAL;

  if (firstReading || temperatureChanged || timerExpired) {
    char temperatureString[16];
    dtostrf(temperatureF, 1, 2, temperatureString);

    if (mqttClient.publish(temperatureTopic.c_str(), temperatureString)) {
      lastPublishedTemperature = temperatureF;
      lastPublishTime = millis();

      Serial.print("Publish " + zone_ID + " Temperature: ");
      Serial.print(temperatureString);
      Serial.print(" F [");
      Serial.print(firstReading ? "INITIAL" : temperatureChanged ? "CHANGE" : "HEARTBEAT");
      Serial.println("]");
    } else {
      Serial.println("ERROR: Temperature publish failed");
    }
  }
}