# Smart HVAC Register System

A secure, IoT-based, multi-zone HVAC register system designed to improve room-to-room temperature regulation through automated airflow control, real-time environmental monitoring, and centralized decision-making.

<img width="887" height="503" alt="731511613-8f01258c-c953-41a1-8c50-018487c71e33" src="https://github.com/user-attachments/assets/51d1f0d6-c3f6-4d0f-ab17-2a7086caf8ad" />

Physical two-zone HVAC prototype and web-based dashboard during system development and integration testing.


## Project Overview

Traditional HVAC systems rely on centrally located thermostats that do not accurately represent temperature conditions throughout a building. This can result in uneven temperature distribution and unnecessary conditioning of already comfortable rooms.

This project addresses these limitations through a network of intelligent HVAC registers that independently monitor room temperatures and dynamically regulate airflow. A Raspberry Pi serves as the central controller, communicating with distributed ESP32 devices over a secured MQTT network.

The system was developed using both simulated and physical hardware, with an emphasis on scalability, cybersecurity, communication efficiency, and user flexibility.

## Key Features

- Independent temperature monitoring and setpoints for up to eight zones.
- Automated register control with heating and cooling support.
- Bitmap-based HVAC demand arbitration.
- Normal, Priority, and Eco operating modes.
- Manual register overrides.
- Automatic device discovery and administrator-approved enrollment.
- Persistent device assignments and zone configurations.
- Real-time device availability monitoring.
- Event-driven MQTT communication.
- TLS encryption, authentication, and role-based access control.
- Centralized web-based dashboard.
- Automatic system initialization and recovery.

## System Architecture

The system consists of a centralized Raspberry Pi hub and distributed ESP32 zone devices communicating over a local wireless network.

```mermaid
flowchart TD
    UI[Web Dashboard] <--> C[Central Controller]
    C <--> M[Mosquitto MQTT Broker]
    M <-->|MQTT over TLS| Z1[ESP32 - Zone 1]
    M <-->|MQTT over TLS| Z2[ESP32 - Zone 2]
    M <-->|MQTT over TLS| ZN[Additional Zones]
    Z1 --- T1[Temperature Sensor]
    Z1 --- S1[Servo Motor]
    Z2 --- T2[Temperature Sensor]
    Z2 --- S2[Servo Motor]
```

**Central Hub:** Processes temperature measurements, evaluates HVAC demand, manages device enrollment, hosts the MQTT broker, and provides the web-based dashboard.

**Zone Devices:** Monitor local temperatures, publish environmental data, and execute register commands received from the central controller.

## Hardware Components

| Component | Purpose |
|---|---|
| Raspberry Pi | Central hub and MQTT broker |
| ESP32-WROOM | Zone microcontroller |
| DS18B20 | Temperature monitoring |
| MG996R Servo | Register actuation |
| 5V 10A Power Supply | External servo power |
| Custom Register Assembly | Physical airflow control |

The physical prototype consists of two independently controlled registers, with additional simulated devices used for scalability testing.

## Technologies

| Category | Technologies |
|---|---|
| Programming | Python, C/C++, JavaScript |
| Web Development | Flask, HTML, CSS |
| Communication | MQTT, Eclipse Mosquitto |
| Security | TLS, OpenSSL, MQTT ACLs |
| Infrastructure | Raspberry Pi, Linux, systemd |
| Data Storage | JSON |
| Testing | Wokwi, Wireshark, MQTT Explorer |
| Version Control | Git |

## HVAC Control Logic

The central controller evaluates temperature measurements against individual zone setpoints and a temperature deadband to determine conditioning requirements.

Each zone supports three operating modes:

| Mode | Description |
|---|---|
| Normal | Participates in standard HVAC demand arbitration. |
| Priority | Can independently establish HVAC demand. |
| Eco | Excluded from standard HVAC demand arbitration. |

HVAC demand is established when more than half of the online Normal zones require conditioned air or when a Priority zone requests conditioning.

Once demand is established, operation continues until the applicable zone temperature requirements are satisfied. Offline zones are excluded from demand calculations.

Bitmaps are utilized to efficiently represent registered zones, operating modes, and conditioning requests.

### Manual Register Overrides

In addition to automated register control, users can manually adjust individual register behavior through the web-based dashboard.

| Override | Description |
|---|---|
| Automatic | Register position is determined by the central controller. |
| Hold Open | Maintains the register in an open position regardless of temperature. |
| Hold Closed | Maintains the register in a closed position regardless of temperature. |
| Comfort | Allows additional conditioning beyond the normal temperature setpoint and deadband. |

The Comfort option dynamically adjusts its availability based on the current HVAC operating mode and zone temperature.

These overrides provide users with greater control over individual zones without requiring changes to their configured temperature setpoints or operating modes.

## Security Implementation

The original implementation utilized a public MQTT broker without authentication or authorization. Security testing identified vulnerabilities involving temperature spoofing and unauthorized device registration.

To address these vulnerabilities, the following security mechanisms were implemented:

- **Private MQTT Broker:** Locally hosted Mosquitto broker, eliminating dependence on external MQTT services.
- **Authentication:** Anonymous connections are disabled, requiring valid MQTT credentials.
- **Manual Device Enrollment:** Unregistered devices require administrator approval before receiving a zone assignment.
- **Role-Based Access Control:** MQTT access control lists restrict client operations according to their assigned responsibilities.
- **TLS Encryption:** Protects credentials, temperature measurements, and register commands during transmission.

### MQTT Topic Permissions

| MQTT Topic | Controller | Zone Device |
|---|---|---|
| `hvac/discovery` | Read | Write |
| `hvac/assignment/+` | Write | Read |
| `hvac/+/temperature` | Read | Write |
| `hvac/+/register_state` | Write | Read |

All MQTT communication occurs over the encrypted listener on port 8883. The standard unencrypted listener on port 1883 is disabled.

## Web-Based Dashboard

The Flask-based dashboard provides centralized monitoring and configuration of the HVAC system.

Users can:

- Monitor temperatures, register states, and device availability.
- Configure individual zone setpoints and operating modes.
- Switch between heating and cooling.
- Manually override register positions.
- Approve or deny device enrollment requests.
- Customize zone labels.
- Monitor overall HVAC demand.

## Performance and Testing

The system was evaluated using physical and simulated devices to assess functionality, communication efficiency, responsiveness, security, and reliability.

| Metric | Result |
|---|---|
| Physical zones | 2 |
| Scalability testing | 4 zones |
| Baseline network capture | 5 minutes |
| Total captured packets | 180 |
| Total network traffic | 13.40 kB |
| Average bandwidth utilization | 357.33 bps |
| Register responsiveness | Under 1 second |
| Baseline communication interruptions | None observed |

Event-driven temperature publications minimize unnecessary network traffic, while periodic heartbeat messages allow the controller to detect disconnected devices.

Additional testing included:

- HVAC demand arbitration.
- Physical register actuation.
- Unauthorized MQTT connection attempts.
- Unauthorized MQTT publications.
- Device enrollment approval and denial.
- Device disconnection and reconnection.
- Central hub restart and configuration recovery.

## Deployment

The Raspberry Pi hosts both the central controller and Mosquitto MQTT broker. Systemd services automatically initialize these components upon startup.

ESP32 devices connect to the local wireless network, establish encrypted MQTT connections, and initiate device discovery. Previously enrolled devices automatically resume operation, while unregistered devices require administrator approval.

## Future Improvements

- Integration with physical HVAC equipment and variable-speed blowers.
- Dynamic register positioning and airflow monitoring.
- Wireless device provisioning.
- Automated credential and certificate rotation.
- Mutual TLS and stronger device-level authorization.
- Additional power optimization techniques.
- Scheduled temperature settings and automation rules.
- Optional smart grid integration.

The current implementation is a functional prototype. Deployment into an actual HVAC system would require additional airflow, pressure, and equipment protection mechanisms.

## Project Status

**Completed — Functional Physical Prototype**

## Author

**Nicklaus Bertich**

Security of IoT Devices — Fall 2026
