**Smart HVAC — Distributed Zone Control System**

A secure, distributed IoT system designed to automate residential HVAC airflow management through intelligent, multi-zone temperature regulation.

**Project Overview**

Traditional residential HVAC systems typically regulate temperature using a centralized thermostat, which can result in inconsistent temperatures throughout a home. 
This project addresses that limitation through independently controlled smart registers that dynamically regulate airflow based on individual zone temperatures, user preferences, and system operating conditions.
The system utilizes a Raspberry Pi as a centralized controller and ESP32 microcontrollers as distributed zone devices. Communication is facilitated through MQTT, while a web-based dashboard provides real-time monitoring, device management, and system configuration.
The project encompasses embedded software development, network communication, cybersecurity, hardware integration, automated decision-making, and system performance evaluation.

<img width="887" height="503" alt="Screenshot 2026-12-06 at 11 36 09 AM" src="https://github.com/user-attachments/assets/8f01258c-c953-41a1-8c50-018487c71e33" />

**Security Considerations**

This project was developed as an academic proof of concept and operates within a controlled, private network environment. Certain configuration values and authentication credentials were hardcoded to simplify development, testing, and live demonstrations.

In a production environment, sensitive information would be managed through secure credential storage, protected configuration files, and device provisioning mechanisms. Additional measures would include automated credential rotation and secure certificate lifecycle management.

These improvements would further strengthen the system's existing security architecture, which incorporates TLS encryption, MQTT authentication, access control lists, and manual device enrollment.
