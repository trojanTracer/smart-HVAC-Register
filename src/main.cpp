#include <Arduino.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ESP32Servo.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <mbedtls/md.h>


// ==================================================
// Device Identification Mode
// ==================================================
#define USE_DYNAMIC_ID true
#define USE_SIMULATED_DEVICE_ID true

#if USE_SIMULATED_DEVICE_ID
  const char* SIMULATED_DEVICE_ID = "device1";
#endif


// ==================================================
// Device Authentication
// ==================================================
const char* DEVICE_SECRET = "57fd5e3c1e475b59437a21d3b4f4f4e523552db799cfc3b5c126458019fe50b5";

String challengeTopic;
String responseTopic;


// ============================================================
// Hardware Configuration
// ============================================================
#define ONE_WIRE_BUS 4
#define SERVO_PIN 18

String device_ID;  // Physical device identity
String zone_ID;    // Logical zone assigned by controller

#if !USE_DYNAMIC_ID
  // Static identification for multi-zone simulation testing
  const char* STATIC_ZONE_ID = "zone1";
#endif


// ============================================================
// Wi-Fi Configuration
// ============================================================
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASSWORD = "";

WiFiClient wifiClient;


// ============================================================
// MQTT Configuration
// ============================================================
const char* MQTT_SERVER = "broker.hivemq.com";
const int MQTT_PORT = 1883;

PubSubClient mqttClient(wifiClient);

String temperatureTopic;
String registerTopic;
String discoveryTopic = "hvac/discovery";
String assignmentTopic;


// ============================================================
// Temperature Sensor
// ============================================================
OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);


// ============================================================
// Temperature Publishing Configuration
// ============================================================
const float TEMPERATURE_CHANGE_THRESHOLD = 1.0;
const unsigned long HEARTBEAT_INTERVAL = 30000;
const unsigned long SENSOR_READ_INTERVAL = 1000;

float lastPublishedTemperature = NAN;

unsigned long lastPublishTime = 0;
unsigned long lastSensorReadTime = 0;


// ============================================================
// Register Servo
// ============================================================
Servo registerServo;


// ============================================================
// HMAC Calculations
// ============================================================
String calculateHMAC(const String& challenge) {

  // Convert the 256-bit hexadecimal secret into 32 bytes
  uint8_t key[32];

  for (int i = 0; i < 32; i++) {
    String byteString = String(DEVICE_SECRET).substring(
      i * 2, i * 2 + 2
    );

    key[i] = (uint8_t)strtoul(
      byteString.c_str(), nullptr, 16
    );
  }

  unsigned char output[32];

  const mbedtls_md_info_t* mdInfo =
      mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);

  int result = mbedtls_md_hmac(
      mdInfo,
      key,
      sizeof(key),
      (const unsigned char*)challenge.c_str(),
      challenge.length(),
      output
  );

  if (result != 0) {
    Serial.println("HMAC calculation failed");
    return "";
  }

  // Convert the resulting HMAC into hexadecimal
  char hexOutput[65];

  for (int i = 0; i < 32; i++) {
    sprintf(hexOutput + (i * 2), "%02x", output[i]);
  }

  hexOutput[64] = '\0';

  return String(hexOutput);
}


// ============================================================
// MQTT Callback
// ============================================================
void mqttCallback(char* topic, byte* payload, unsigned int length) {

  Serial.print("Received MQTT message on: ");
  Serial.println(topic);
  String command = "";

  // Convert the MQTT payload into a String.
  for (unsigned int i = 0; i < length; i++) {
    command += (char)payload[i];
  }

  // Respond to an authentication challenge
  if (String(topic) == challengeTopic) {

    Serial.println("Authentication challenge received");

    String response = calculateHMAC(command);

    if (response.length() != 64) {
      Serial.println("Authentication response failed");
      return;
    }

    mqttClient.publish(
      responseTopic.c_str(),
      response.c_str()
    );

    Serial.println("Authentication response sent");
    return;
  }

  Serial.print("MQTT command received: ");
  Serial.println(command);

  // Assignment check before register - command logic
  // MQTT topic construction after successful assignment
  if (String(topic) == assignmentTopic) {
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

    Serial.println();
    Serial.println("Begin Publishing Data");
    Serial.println("---------------------");
    return;
  }


  // Move the register servo based on the controller command.
  if (String(topic) == registerTopic && command == "OPEN") {
    registerServo.write(90);
    Serial.println("Register: OPEN");
  }
  else if (String(topic) == registerTopic && command == "CLOSED") {
    registerServo.write(0);
    Serial.println("Register: CLOSED");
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
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD, 6);
  Serial.println("Connecting to WiFi");

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.println("WiFi Connected!");

  Serial.print("IP Address: ");
  Serial.println(WiFi.localIP());

  //Get the device identity
  #if USE_SIMULATED_DEVICE_ID
    device_ID = SIMULATED_DEVICE_ID;
  #else
    device_ID = WiFi.macAddress();
  #endif

  Serial.print("Device ID: ");
  Serial.println(device_ID);

  Serial.print("Device ID: ");
  Serial.println(device_ID);

  //Populate the MQTT topic after Device ID is successful
  assignmentTopic = "hvac/assignment/" + device_ID;
  challengeTopic = "hvac/auth/challenge/" + device_ID;
  responseTopic = "hvac/auth/response/" + device_ID;

  Serial.print("Assignment topic: ");
  Serial.println(assignmentTopic);

  
  // ----------------------------------------------------------
  // Device Identification
  // ----------------------------------------------------------
  #if USE_DYNAMIC_ID
  // Zone ID will be assigned by the central controller
    zone_ID = "";
  #else
  // Zone ID manually configured
    zone_ID = STATIC_ZONE_ID;

    temperatureTopic = "hvac/" + String(zone_ID) + "/temperature";
    registerTopic = "hvac/" + String(zone_ID) + "/register_state";
  #endif


  // ----------------------------------------------------------
  // MQTT Connection
  // ----------------------------------------------------------
  mqttClient.setServer(MQTT_SERVER, MQTT_PORT);
  mqttClient.setBufferSize(256);
  mqttClient.setCallback(mqttCallback);

  Serial.println();
  Serial.println("Connecting to MQTT");

  while (!mqttClient.connected()) {
    String clientId = "SmartHVAC-" + device_ID + "-";
    clientId += String(random(0xffff), HEX);

    if (mqttClient.connect(clientId.c_str())) {
      Serial.println("MQTT Connected!");

    #if USE_DYNAMIC_ID
      mqttClient.subscribe(assignmentTopic.c_str());
      mqttClient.subscribe(challengeTopic.c_str());

      Serial.println("Waiting for MQTT subscriptions...");

      unsigned long startTime = millis();

      while (millis() - startTime < 1000) {
        mqttClient.loop();
        delay(10);
      }

    mqttClient.publish(discoveryTopic.c_str(), device_ID.c_str());

    Serial.print("Discovery request sent: ");
    Serial.println(device_ID);

      Serial.print("Subscribed to assignment topic: ");
      Serial.println(assignmentTopic);

      mqttClient.publish(discoveryTopic.c_str(), device_ID.c_str());
      Serial.print("Discovery request sent: ");
      Serial.println(device_ID);
    #else
      mqttClient.subscribe(registerTopic.c_str());
      
      Serial.println();
      Serial.print("Subscribed to: ");
      Serial.println(registerTopic);

      Serial.println();
      Serial.println("Begin Publishing Data");
      Serial.println("---------------------");
    #endif
    }
    else {
      Serial.print(".");
      delay(1000);
    }
  }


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

  // Report a lost MQTT connection.
  if (!mqttClient.connected()) {
    Serial.print("MQTT DISCONNECTED, state = ");
    Serial.println(mqttClient.state());
  }

  // Process incoming MQTT messages.
  mqttClient.loop();

  #if USE_DYNAMIC_ID
    // Do not begin normal zone operation until the
    // central controller has assigned a zone ID.
    if (zone_ID == "") {
      delay(100);
      return;
    }
  #endif

  
  // ----------------------------------------------------------
  // Temperature Reading and Publishing
  // ----------------------------------------------------------
  // Read the temperature sensor once per second
  unsigned long currentTime = millis();

  if (currentTime - lastSensorReadTime < SENSOR_READ_INTERVAL)
    return;

  lastSensorReadTime = currentTime;

  sensors.requestTemperatures();

  float temperatureF = sensors.getTempFByIndex(0);

  // Reject invalid sensor readings
  if (temperatureF == DEVICE_DISCONNECTED_F || isnan(temperatureF)) {
    Serial.println("Invalid temperature reading");
    return;
  }

  // Determine whether publication is necessary
  bool firstReading = isnan(lastPublishedTemperature);

  bool temperatureChanged = !firstReading && fabs(temperatureF - lastPublishedTemperature) >= TEMPERATURE_CHANGE_THRESHOLD;

  bool heartbeatDue = currentTime - lastPublishTime >= HEARTBEAT_INTERVAL;

  if (firstReading || temperatureChanged || heartbeatDue) {
    char temperatureString[16];
    dtostrf(temperatureF, 1, 2, temperatureString);

    bool published = mqttClient.publish( temperatureTopic.c_str(), temperatureString);

    if (published) {
        lastPublishedTemperature = temperatureF;
        lastPublishTime = millis();

        Serial.print("Published ");
        Serial.print(zone_ID);
        Serial.print(" temperature: ");
        Serial.print(temperatureString);
        Serial.println(" F");
    }
    else {
        Serial.println("ERROR: Temperature publish failed");
    }
  }
}