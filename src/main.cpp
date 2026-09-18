#include <Arduino.h>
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

const char* ZONE_ID = "zone1";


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


  // ----------------------------------------------------------
  // Initialize MQTT Topics
  // ----------------------------------------------------------

  temperatureTopic = "hvac/" + String(ZONE_ID) + "/temperature";
  registerTopic = "hvac/" + String(ZONE_ID) + "/register_state";


  // ----------------------------------------------------------
  // MQTT Connection
  // ----------------------------------------------------------

  mqttClient.setServer(MQTT_SERVER, MQTT_PORT);
  mqttClient.setCallback(mqttCallback);

  Serial.println();
  Serial.println("Connecting to MQTT");

  while (!mqttClient.connected()) {
    String clientId = "SmartHVAC-" + String(ZONE_ID) + "-";
    clientId += String(random(0xffff), HEX);

    if (mqttClient.connect(clientId.c_str())) {
      Serial.println("MQTT Connected!");

      mqttClient.subscribe(registerTopic.c_str());

      Serial.println();
      Serial.print("Subscribed to: ");
      Serial.println(registerTopic);

      Serial.println();
      Serial.println("Begin Publishing Data");
      Serial.println("---------------------");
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

  Serial.print("Publish " + String{ZONE_ID} +  " Temperature: ");
  Serial.print(temperatureString);
  Serial.println(" F");

  delay(100);
}