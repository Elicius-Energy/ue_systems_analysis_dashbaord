import time
import struct
import numpy as np
import paho.mqtt.client as mqtt
from crc import crc32_standard, crc32_stm32

# Broker settings
BROKER = "node.kaatru.org"
PORT = 1883
TOPIC = "uesystem/VIBMON-00000001/data"

# Header struct definition
HEADER_FORMAT = "<I H 16s 8s I I H I I B B h B B 2s"
SYNC_WORD = 0x55AA55AA
HEADER_VERSION = 1
DEVICE_ID = "VIBMON-00000001"
FW_VERSION = "v1.0.3"
SAMPLE_RATE = 5000  # Hz
NUM_SAMPLES = 4096
ADC_RESOLUTION = 24
SENSOR_GAIN = 1
BOARD_TEMP = 282    # 28.2 C * 10
ACQ_MODE = 1
SIGNAL_HEALTH = 98

# Scaling factor (1g = 1,000,000 counts)
ACCEL_SCALE = 1e-6

def generate_vibration_signal(num_samples: int, fs: float, acquisition_num: int) -> np.ndarray:
    """
    Generates realistic vibration signal for a rolling-element bearing with an outer-race fault:
    - Shaft frequency (1X = 29.17 Hz for 1750 RPM)
    - BPFO component (Outer race fault = 3.05 * 29.17 = 89 Hz)
    - Impact impulses at BPFO interval modulating a high-frequency resonance (1200 Hz)
    - Random Gaussian noise
    """
    t = np.arange(num_samples) / fs
    
    # 1. Shaft unbalance component (29.17 Hz)
    f_shaft = 29.17
    shaft_signal = 0.15 * np.sin(2.0 * np.pi * f_shaft * t)
    
    # 2. Outer race fault (BPFO = 89.0 Hz)
    # Generates periodic impacts that decay exponentially
    f_bpfo = 89.0
    impact_period = 1.0 / f_bpfo
    
    # Generate impact train
    impacts = np.zeros_like(t)
    # Spacing of impacts
    num_impacts = int(t[-1] / impact_period)
    beta = 300.0  # decay rate
    f_res = 1200.0  # bearing resonance frequency
    
    for i in range(num_impacts + 1):
        t_impact = i * impact_period
        # Relative time offset
        t_diff = t - t_impact
        mask = (t_diff >= 0) & (t_diff < 0.05)
        # Exponentially decaying sine wave representing structure resonance
        impacts[mask] += 1.2 * np.exp(-beta * t_diff[mask]) * np.sin(2.0 * np.pi * f_res * t_diff[mask])
        
    # Amplitude modulation of impacts by shaft rotation (load zone modulation)
    modulation = 1.0 + 0.5 * np.sin(2.0 * np.pi * f_shaft * t)
    bearing_fault_signal = impacts * modulation

    # 3. Add white noise
    noise = np.random.normal(0.0, 0.2, num_samples)
    
    # Combine signals (units in g)
    g_signal = shaft_signal + bearing_fault_signal + noise
    
    # Convert g to raw int32 values (1g = 1e6 counts)
    raw_signal = (g_signal / ACCEL_SCALE).astype(np.int32)
    
    return raw_signal

def build_packet(acq_num: int) -> bytes:
    # 1. Generate payload
    samples = generate_vibration_signal(NUM_SAMPLES, SAMPLE_RATE, acq_num)
    payload_bytes = samples.tobytes()

    # 2. Build Header
    now = time.time()
    sec = int(now)
    ms = int((now % 1) * 1000)

    header_bytes = struct.pack(
        HEADER_FORMAT,
        SYNC_WORD,
        HEADER_VERSION,
        DEVICE_ID.encode('utf-8')[:16].ljust(16, b'\x00'),
        FW_VERSION.encode('utf-8')[:8].ljust(8, b'\x00'),
        acq_num,
        sec,
        ms,
        SAMPLE_RATE,
        NUM_SAMPLES,
        ADC_RESOLUTION,
        SENSOR_GAIN,
        BOARD_TEMP,
        ACQ_MODE,
        SIGNAL_HEALTH,
        b'\x00\x00'  # reserved
    )

    # 3. Compute CRC32 of header + payload
    full_body = header_bytes + payload_bytes
    crc_val = crc32_standard(full_body)
    
    # Pack CRC in footer (4 bytes, little endian)
    footer_bytes = crc_val.to_bytes(4, byteorder='little')

    return full_body + footer_bytes

def main():
    print(f"Connecting to MQTT broker: {BROKER}:{PORT}...")
    client = mqtt.Client()
    
    try:
        client.connect(BROKER, PORT, 60)
    except Exception as e:
        print(f"Failed to connect to broker: {e}")
        return

    print(f"Successfully connected. Publishing to topic '{TOPIC}' every 1.5 seconds...")
    print("Press Ctrl+C to terminate simulation.")
    
    acq_num = 1
    
    try:
        while True:
            # Recompute board temperature slightly dynamically for realism
            global BOARD_TEMP
            BOARD_TEMP = int(280 + np.random.uniform(-3, 3))
            
            packet_bytes = build_packet(acq_num)
            
            # Publish payload
            client.publish(TOPIC, packet_bytes)
            
            print(f"[{time.strftime('%H:%M:%S')}] Published Packet #{acq_num} | Size: {len(packet_bytes)} bytes | Temp: {BOARD_TEMP/10.0} C")
            
            acq_num += 1
            time.sleep(1.5)
            
    except KeyboardInterrupt:
        print("\nStopping simulated telemetry publisher...")
    finally:
        client.disconnect()
        print("Disconnected.")

if __name__ == "__main__":
    main()
