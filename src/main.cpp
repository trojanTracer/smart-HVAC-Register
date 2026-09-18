#include <Arduino.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ESP32Servo.h>
#include <WiFi.h>
#include <PubSubClient.h>


// ==================================================
// Device Identification Mode
// ==================================================

#define USE_DYNAMIC_ID true
#define USE_SIMULATED_DEVICE_ID true

#if USE_SIMULATED_DEVICE_ID
  const char* SIMULATED_DEVICE_ID = "device1";
#endif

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

  sensors.requestTemperatures();

  float temperatureF = sensors.getTempFByIndex(0);

  char temperatureString[8];
  dtostrf(temperatureF, 1, 2, temperatureString);

  bool published = mqttClient.publish(
    temperatureTopic.c_str(),
    temperatureString
  );

  // Print error message if failure to publish temperature reading
  if (!published)
    Serial.println("ERROR: Temperature publish failed");

  Serial.print("Publish " + String{zone_ID} +  " Temperature: ");
  Serial.print(temperatureString);
  Serial.println(" F");

  delay(100);
}