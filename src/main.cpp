#include <Arduino.h>
#include <math.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ESP32Servo.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <time.h>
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

WiFiClientSecure wifiClient;

// ============================================================
// MQTT Configuration
// ============================================================

const char* MQTT_SERVER = "hvac-hub.local";
const int MQTT_PORT = 8883;

const char* MQTT_USERNAME = "hvac-device";
const char* MQTT_PASSWORD = "Cookiemonster420!";

// Paste the public CA certificate from ~/hvac-certs/ca.crt here.
const char* ROOT_CA = R"PEM(
-----BEGIN CERTIFICATE-----
MIIFGzCCAwOgAwIBAgIUOtoDGxt2Q2OXaW3jrGOeg/t0keIwDQYJKoZIhvcNAQEL
BQAwHTEbMBkGA1UEAwwSU21hcnQgSFZBQyBSb290IENBMB4XDTI2MTIwMzAzMDMw
MloXDTM2MTEzMDAzMDMwMlowHTEbMBkGA1UEAwwSU21hcnQgSFZBQyBSb290IENB
MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKCAgEAmdlzUrFXntUZGA/em0Qj
hL5xr6ztvtAFGlZdnnRbUl0jPrinoqOd8NC5RMr2c+297ENCBQVoEROCxSyzXI/O
YbTS9zjeblcBhxDxIJ+zdrBGC2vApFvOFHaakOb+Ds0Fb4ffzywZr9h8iKWcv1zA
Fs07by5TPsUvI68h+LUeUcVsce0o1R8mMlcNqlSKOkHssf49dEUTboSSBiaVBA0o
9Ls1uD51kK+YS6gyUX09nld2m0AuabU6QAsM+YOSeTGmvyEvINXfGGgi6qAdEQli
1wz3Cl+CExHB4YeKw1ID1yt38FNxHOm5fNP/gqI4V5ypxNWSQ4qXe8JjWbRcNU1u
v8XLscseFN888UNa+DdidKZXcKEumfXcn3VS015+qFqkPSMLm0rApxt8LEi8y6KN
+Tppukdas+8AuLWzljDiwEyJ8vqR6R2WH0dPbhFWpFzrm3WIUFFf0MTRoc2TFYaH
7HPPphlw70mBb3JhSklBKLvW0d6cPpXrc0/0dKcao2lEbBzBuG9XsZcsL06G1OIK
EGw1dv2M2Oejcbje01NdImC2GeZU6k3n+/SGguK2o3xe/GFvAJxqfmaly0nLyM5H
0D09oQw8D0m1Dm1QQjeZbIOujMv6Kqau94k+UVODJsZy4RCY+3c33o/dVuCNSXyG
3DGJX5ZNJ5vuOGI4zy1dfR8CAwEAAaNTMFEwHQYDVR0OBBYEFOQId6d+OaIhleN8
kqp10/M/e3koMB8GA1UdIwQYMBaAFOQId6d+OaIhleN8kqp10/M/e3koMA8GA1Ud
EwEB/wQFMAMBAf8wDQYJKoZIhvcNAQELBQADggIBAG4TEeuZIlHbHfvafIOd3r7X
EPr/aIbdpxBZTAXAkM9aDCVHevcsX98dDPVe2Vij5bc1ZpObZ0EdFMFAsluluttm
ZNL21SKFjjMIsTVdzuWm5QtvNKEoD45r7JWr7ewoEF5zJba0GWX+1xofUblsdhym
86T3Vdps8SutsYxo5mLCtba3z2AGCKSql1I3H4A/1hYFbeaA4GFCimtA6hqkSuZA
DQq8qf9z6DUNqpP6cA54BIA/BUzipJi6Z8zVm6SxF+3b41zu93vj6SkJXoZ34Obu
J5J1I3WeXKm2TbW5PsUO8u0ex9DTsTTV58zKbw8OgfD28WfIHEt28GzL5+FCtUWW
n38V4nxz3pSAlJdweF42TLRYMqqjP8L0d2Ux1qJLmOUteaMK+DdyMT6GCPJYgr/s
40GGlMGiR/QjddXayvBV352fsqJpqpXhTFVNfaly0bca+GVFJW0lPtYixmKgaemj
bro1lS8+tgjuqmH1uxHc4w2Awd7IH9Pe0wXiJXk582kqNiVsKiWAqgE3DBN98Z/F
mJhrYgvTVJpuELQoUpKkhTbD50WIKa3p2ApOOYirkB1NL0C73EMdLwbHqnl/CICI
fKoyODTML0+9WWhBCDYpFMBOitkTxIn73//+wkbBXy6ETkrKtEY+S+4v2vvNVNZ0
LNTXCXBBAGNE23R2EyaJ
-----END CERTIFICATE-----
)PEM";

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

  // Synchronize the clock before validating the broker certificate.
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");

  Serial.println("Synchronizing system clock...");

  struct tm timeinfo;

  while (!getLocalTime(&timeinfo, 5000)) {
    Serial.println("Waiting for time synchronization...");
    delay(1000);
  }

  Serial.println("System clock synchronized!");
  Serial.println(&timeinfo, "%Y-%m-%d %H:%M:%S UTC");

  wifiClient.setCACert(ROOT_CA);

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