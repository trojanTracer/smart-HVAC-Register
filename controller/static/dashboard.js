// ============================================================
// Dashboard Updates
// ============================================================

async function updateDashboard() {
    try {
        const response = await fetch("/api/status");

        if (!response.ok) {
            throw new Error("Dashboard status request failed");
        }

        const data = await response.json();

        // Keep the mode selector synchronized with the controller.
        document.getElementById("mode").value = data.mode.toLowerCase();

        // Keep updating the zone label
        const labelElement = document.getElementById(`label-${zoneId}`);
        if (labelElement) labelElement.textContent = zone.label;

        // Display whether current zone demand requires HVAC operation.
        const hvacDemandElement = document.getElementById("hvac-demand");

        if (hvacDemandElement)
            hvacDemandElement.textContent = data.hvac_demand ? "ON" : "OFF";

        // Update the displayed state of each discovered zone.
        for (const [zoneId, zone] of Object.entries(data.zones)) {
            const statusElement =
                document.getElementById(`status-${zoneId}`);

            const setpointElement =
                document.getElementById(`setpoint-${zoneId}`);

            const temperatureElement =
                document.getElementById(`temperature-${zoneId}`);

            const registerElement =
                document.getElementById(`register-${zoneId}`);

            // Update zone connectivity status.
            if (statusElement) {
                const statusText =
                    statusElement.querySelector(".status-text");

                if (zone.online) {
                    statusText.textContent = "ONLINE";
                    statusElement.classList.remove("offline");
                } else {
                    statusText.textContent = "OFFLINE";
                    statusElement.classList.add("offline");
                }
            }

            // Update zone setpoint.
            if (setpointElement) {
                setpointElement.textContent =
                    `${zone.setpoint.toFixed(1)}°F`;
            }

            // Update current temperature.
            if (temperatureElement) {
                temperatureElement.textContent =
                    zone.temperature.toFixed(1);
            }

            // Update register state and its corresponding CSS class.
            if (registerElement) {
                registerElement.textContent = zone.register_state;

                registerElement.className =
                    `register ${zone.register_state.toLowerCase()}`;
            }
        }
    } catch (error) {
        console.error("Dashboard update failed:", error);
    }

    // Keep the mode selector synchronized with the controller.
    document.getElementById("mode").value = data.mode.toLowerCase();

    // Update the number of currently connected zones.
    const connectedZonesElement = document.getElementById("connected-zones");

    if (connectedZonesElement)
        connectedZonesElement.textContent = data.connected_zones;

    // Update the current HVAC demand state.
    const hvacDemandElement = document.getElementById("hvac-demand");

    if (hvacDemandElement) 
        hvacDemandElement.textContent = data.hvac_demand ? "ON" : "OFF";
}


async function editZoneLabel(zoneId) {

    const labelElement = document.getElementById(`label-${zoneId}`);

    const currentLabel = labelElement.textContent.trim();

    const newLabel = prompt(
        "Enter a new name for this zone:",
        currentLabel
    );

    // User pressed Cancel.
    if (newLabel === null) {
        return;
    }

    const trimmedLabel = newLabel.trim();

    if (!trimmedLabel) {
        alert("Zone label cannot be empty.");
        return;
    }

    try {
        const response = await fetch(
            `/api/zones/${zoneId}/label`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    label: trimmedLabel
                })
            }
        );

        const data = await response.json();

        if (!response.ok) {
            alert(data.error || "Unable to rename zone.");
            return;
        }

        labelElement.textContent = data.label;

    } catch (error) {
        console.error("Failed to rename zone:", error);
        alert("Unable to communicate with the controller.");
    }
}


// ============================================================
// Setpoint Controls
// ============================================================

async function changeSetpoint(zoneId, action) {
    try {
        const response = await fetch(
            `/api/zones/${zoneId}/setpoint/${action}`,
            {
                method: "POST"
            }
        );

        if (!response.ok) {
            throw new Error("Setpoint update failed");
        }

        const data = await response.json();

        const setpointElement =
            document.getElementById(`setpoint-${zoneId}`);

        if (setpointElement) {
            setpointElement.textContent =
                `${data.setpoint.toFixed(1)}°F`;
        }
    } catch (error) {
        console.error("Setpoint change failed:", error);
    }
}


// ============================================================
// HVAC Mode Control
// ============================================================

const modeSelect = document.getElementById("mode");

modeSelect.addEventListener("change", async function () {
    try {
        const selectedMode = modeSelect.value;

        const response = await fetch("/api/mode", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                mode: selectedMode
            })
        });

        if (!response.ok) {
            throw new Error("Mode update failed");
        }

        const data = await response.json();

        console.log("HVAC mode changed to:", data.mode);
    } catch (error) {
        console.error("Mode change failed:", error);
    }
});


// ============================================================
// Dashboard Polling
// ============================================================

// Refresh dashboard data once per second.
setInterval(updateDashboard, 1000);