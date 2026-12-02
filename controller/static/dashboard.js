// ============================================================
// Dashboard Updates
// ============================================================


const pendingOperatingModes = new Set();
let operatingModeRevision = 0;

async function updateDashboard() {
    const revision = operatingModeRevision;
    try {
        const response = await fetch("/api/status");

        if (!response.ok) {
            throw new Error("Dashboard status request failed");
        }

        const data = await response.json();

        // Synchronize the HVAC mode selector.
        document.getElementById("mode").value =
            data.mode.toLowerCase();

        // Update connected zone count.
        const connectedZonesElement =
            document.getElementById("connected-zones");

        if (connectedZonesElement) {
            connectedZonesElement.textContent = data.connected_zones;
        }

        // Update HVAC demand.
        const hvacDemandElement =
            document.getElementById("hvac-demand");

        if (hvacDemandElement && revision === operatingModeRevision && !pendingOperatingModes.size) {
            hvacDemandElement.textContent =
                data.hvac_demand ? "ON" : "OFF";
        }

        // Update each zone.
        for (const [zoneId, zone] of Object.entries(data.zones)) {

            // Synchronize operating mode without overwriting a pending change.
            if (revision === operatingModeRevision && !pendingOperatingModes.has(zoneId)) {
                renderOperatingMode(zoneId, zone.operating_mode);
            }

            // Update zone label.
            const labelElement =
                document.getElementById(`label-${zoneId}`);

            if (labelElement) {
                labelElement.textContent = zone.label;
            }

            // Update connectivity status.
            const statusElement =
                document.getElementById(`status-${zoneId}`);

            if (statusElement) {
                const statusText =
                    statusElement.querySelector(".status-text");

                if (statusText) {
                    statusText.textContent =
                        zone.online ? "ONLINE" : "OFFLINE";
                }

                statusElement.classList.toggle(
                    "offline", !zone.online
                );
            }

            // Update setpoint.
            const setpointElement =
                document.getElementById(`setpoint-${zoneId}`);

            if (setpointElement) {
                setpointElement.textContent =
                    `${zone.setpoint.toFixed(1)}°F`;
            }

            // Update temperature.
            const temperatureElement =
                document.getElementById(`temperature-${zoneId}`);

            if (temperatureElement) {
                temperatureElement.textContent =
                    zone.temperature.toFixed(1);
            }

            // Update register state.
            const registerElement =
                document.getElementById(`register-${zoneId}`);

            if (registerElement) {
                registerElement.textContent =
                    zone.register_state;

                registerElement.className =
                    `register ${zone.register_state.toLowerCase()}`;
            }
        }

    } catch (error) {
        console.error("Dashboard update failed:", error);
    }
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
// Zone Operating Mode Controls
// ============================================================

const operatingModeDescriptions = {
    NORMAL: "Participates in majority-based HVAC arbitration.",
    PRIORITY: "Can independently trigger HVAC demand.",
    ECO: "Receives conditioned air without triggering HVAC demand."
};

function renderOperatingMode(zoneId, mode) {
    const control = document.getElementById(`operating-mode-${zoneId}`);
    if (!control || !Object.hasOwn(operatingModeDescriptions, mode)) return;

    for (const button of control.querySelectorAll("[data-mode]")) {
        const selected = button.dataset.mode === mode;
        button.classList.toggle("selected", selected);
        button.setAttribute("aria-pressed", String(selected));
    }
    control.querySelector(".operating-mode-description").textContent =
        operatingModeDescriptions[mode];
}

async function changeOperatingMode(zoneId, mode) {
    const control = document.getElementById(`operating-mode-${zoneId}`);
    if (!control || pendingOperatingModes.has(zoneId)) return;

    pendingOperatingModes.add(zoneId);
    operatingModeRevision++;
    const buttons = control.querySelectorAll("[data-mode]");
    buttons.forEach(button => button.disabled = true);

    try {
        const response = await fetch(`/api/zones/${encodeURIComponent(zoneId)}/mode`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Operating mode update failed");
        renderOperatingMode(zoneId, data.operating_mode);
    } catch (error) {
        console.error("Operating mode change failed:", error);
        alert(error.message);
    } finally {
        pendingOperatingModes.delete(zoneId);
        operatingModeRevision++;
        buttons.forEach(button => button.disabled = false);
        updateDashboard();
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