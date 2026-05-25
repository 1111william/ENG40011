from flask import Flask, render_template_string, jsonify
import time
import random
import threading
import requests
import numpy as np

try:
    import serial
except ImportError:
    serial = None


app = Flask(__name__)

# =========================
# configuration area
# =========================

USE_REAL_EEG = False   # when connect with an EEG set as True
SERIAL_PORT = "/dev/ttyUSB0"   # /dev/ttyUSB0 or /dev/ttyACM0
BAUD_RATE = 115200
last_alert_time = 0
ALERT_COOLDOWN = 60  # seconds

latest_data = {
    "eeg": 0,
    "risk": 0,
    "status": "Normal",
    "timestamp": time.time()
}

eeg_buffer = []

# =========================
# Alert function (optional, can be triggered on high risk)
# =========================

TELEGRAM_BOT_TOKEN = "8709121990:AAF3_AtvOQ-VCYCPaObYl3ht1avulVffqUw"

def get_all_chat_ids():

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"

    response = requests.get(url)

    data = response.json()

    chat_ids = []

    for item in data["result"]:

        chat_id = item["message"]["chat"]["id"]

        # Avoid duplicates
        if chat_id not in chat_ids:
            chat_ids.append(chat_id)

    return chat_ids


def send_phone_alert(risk, eeg_value):

    send_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

    message = (
        f"⚠️ Warning: High seizure risk detected!\n"
        f"Risk Level: {risk}\n"
        f"EEG Value: {eeg_value}"
    )

    chat_ids = get_all_chat_ids()

    for chat_id in chat_ids:

        payload = {
            "chat_id": chat_id,
            "text": message
        }

        try:
            requests.post(send_url, data=payload)
            print(f"Alert sent to {chat_id}")

        except Exception as e:
            print(f"Failed to send to {chat_id}: {e}")


# =========================
# EEG data reading functions
# =========================

def read_simulated_eeg():
    """
    Simulate EEG signal.
    Used for demonstration when no real EEG device is available.
    """
    base_signal = random.uniform(-30, 30)

    # Occasionally simulate abnormal fluctuations
    if random.random() < 0.05:
        base_signal += random.uniform(80, 150)

    return base_signal


def read_serial_eeg(ser):
    """
    Read EEG data from the serial port.
    Assumes the EEG device outputs a number per line, e.g.:
    23.5
    18.2
    90.1
    """
    try:
        line = ser.readline().decode("utf-8").strip()
        return float(line)
    except:
        return 0


# =========================
# Simple signal processing and risk assessment
# =========================

def calculate_risk(buffer):
    """
    Simplified seizure likelihood assessment.
    Note: This is not a medical-grade prediction, just a prototype demonstration.
    """
    if len(buffer) < 50:
        return 0

    data = np.array(buffer[-100:])

    amplitude = np.max(data) - np.min(data)
    std_dev = np.std(data)

    # Simplified risk model
    risk = (amplitude * 0.004) + (std_dev * 0.01)

    risk = min(risk, 1.0)
    return round(risk, 2)


def get_status(risk):
    if risk >= 0.75:
        return "High Risk"
    elif risk >= 0.45:
        return "Medium Risk"
    else:
        return "Normal"


# =========================
# Background EEG data collection thread
# =========================

def eeg_loop():
    global latest_data, eeg_buffer

    ser = None

    if USE_REAL_EEG:
        if serial is None:
            print("pyserial not installed.")
            return

        try:
            ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
            print(f"Connected to EEG device on {SERIAL_PORT}")
        except Exception as e:
            print("Failed to connect EEG device:", e)
            return

    while True:
        if USE_REAL_EEG:
            eeg_value = read_serial_eeg(ser)
        else:
            eeg_value = read_simulated_eeg()

        eeg_buffer.append(eeg_value)

        if len(eeg_buffer) > 500:
            eeg_buffer = eeg_buffer[-500:]

        risk = calculate_risk(eeg_buffer)
        status = get_status(risk)
        global last_alert_time
        if risk >= 0.75:
            current_time = time.time()
            
            if current_time - last_alert_time > ALERT_COOLDOWN:
                send_phone_alert(risk, eeg_value)
                last_alert_time = current_time

        latest_data = {
            "eeg": round(eeg_value, 2),
            "risk": risk,
            "status": status,
            "timestamp": time.time()
        }

        time.sleep(0.1)


# =========================
# Web Interface
# =========================

HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>EEG Seizure Prediction Prototype</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background: #f3f5f7;
            padding: 40px;
        }

        .card {
            background: white;
            padding: 30px;
            border-radius: 16px;
            max-width: 600px;
            margin: auto;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }

        h1 {
            text-align: center;
        }

        .value {
            font-size: 32px;
            margin: 20px 0;
        }

        .normal {
            color: green;
        }

        .medium {
            color: orange;
        }

        .high {
            color: red;
        }

        .bar {
            width: 100%;
            background: #ddd;
            height: 24px;
            border-radius: 12px;
            overflow: hidden;
        }

        .fill {
            height: 100%;
            width: 0%;
            background: #007bff;
        }
    </style>
</head>
<body>
    <div class="card">
        <h1>EEG Monitoring Prototype</h1>

        <p class="value">EEG Value: <span id="eeg">0</span></p>
        <p class="value">Risk: <span id="risk">0</span></p>
        <p class="value">Status: <span id="status">Normal</span></p>

        <div class="bar">
            <div class="fill" id="riskBar"></div>
        </div>
    </div>

    <script>
        async function updateData() {
            const response = await fetch("/data");
            const data = await response.json();

            document.getElementById("eeg").innerText = data.eeg;
            document.getElementById("risk").innerText = data.risk;
            document.getElementById("status").innerText = data.status;

            const statusElement = document.getElementById("status");
            statusElement.className = "";

            if (data.status === "High Risk") {
                statusElement.classList.add("high");
            } else if (data.status === "Medium Risk") {
                statusElement.classList.add("medium");
            } else {
                statusElement.classList.add("normal");
            }

            document.getElementById("riskBar").style.width = (data.risk * 100) + "%";
        }

        setInterval(updateData, 500);
        updateData();
    </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/data")
def data():
    return jsonify(latest_data)


# =========================
# Main Program
# =========================

if __name__ == "__main__":
    thread = threading.Thread(target=eeg_loop)
    thread.daemon = True
    thread.start()

    app.run(host="0.0.0.0", port=8000, debug=True)