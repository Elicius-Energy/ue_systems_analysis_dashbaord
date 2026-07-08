import os

# Application directory
APP_DIR = os.path.dirname(os.path.abspath(__file__))

# MQTT Configuration Defaults
DEFAULT_MQTT_BROKER = "node.kaatru.org"
DEFAULT_MQTT_PORT = 1883
DEFAULT_MQTT_TOPIC = "uesystem/VIBMON-00000001/data"
DEFAULT_MQTT_KEEPALIVE = 60
DEFAULT_MQTT_CLIENT_ID = "VibrationAnalyzerDesktop"

# SQLite Database Settings
DEFAULT_DB_PATH = os.path.join(APP_DIR, "vibration_data.db")

# Calibration and Scaling Settings
# Scale raw 32-bit samples to Gs. Default: 1e-6 (assumes raw units are micro-g)
DEFAULT_ACCEL_SCALE = 1e-6 

# CRC Verification Settings
# Options: "standard" (IEEE 802.3), "stm32" (STM32 hardware CRC), "none" (skip CRC check)
DEFAULT_CRC_TYPE = "standard" 

# UI Defaults
DEFAULT_THEME = "dark"
PLOT_BACKGROUND = "#0b121e"  # Deep blue-black
PLOT_GRID_COLOR = "#1f2e46"  # Dark blue-gray
PLOT_TRACE_COLOR = "#00ffcc" # Neon cyan-white trace
ACCENT_COLOR = "#0055ff"     # Pure electric blue

# Bearing Default Parameters (For demonstration)
DEFAULT_RPM = 1750.0
DEFAULT_BALLS = 9
DEFAULT_BALL_DIAMETER = 7.5  # mm
DEFAULT_PITCH_DIAMETER = 39.0 # mm
DEFAULT_CONTACT_ANGLE = 0.0   # degrees

# Signal Processing Defaults
FFT_SIZES = [1024, 2048, 4096, 8192, 16384, 32768]
WINDOW_FUNCTIONS = ["Hanning", "Hamming", "Blackman", "Flat Top", "Rectangular"]
FFT_AVERAGES = ["None", "Linear", "Exponential", "Peak Hold"]
Y_AXIS_UNITS = ["g", "m/s²", "mm/s", "dB"]
dB_REFERENCE_ACCEL = 1e-6 # 1 micro-g
dB_REFERENCE_VEL = 1e-9   # 1 nm/s (or 1e-6 mm/s)
