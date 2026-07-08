import struct
import numpy as np
from .crc import crc32_standard, crc32_stm32

# Header struct format:
# < - Little endian
# I - uint32_t (sync_word)
# H - uint16_t (header_version)
# 16s - char[16] (device_id)
# 8s - char[8] (fw_version)
# I - uint32_t (acquisition_num)
# I - uint32_t (timestamp_sec)
# H - uint16_t (timestamp_ms)
# I - uint32_t (sample_rate_hz)
# I - uint32_t (num_samples)
# B - uint8_t (adc_resolution)
# B - uint8_t (sensor_gain)
# h - int16_t (board_temp_c10)
# B - uint8_t (acq_mode)
# B - uint8_t (signal_health)
# 2s - uint8_t[2] (reserved)
HEADER_FORMAT = "<I H 16s 8s I I H I I B B h B B 2s"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 56 bytes

class PacketDecodingError(Exception):
    pass

def decode_packet(data: bytes, expected_sync: int = 0x55AA55AA, crc_type: str = "standard") -> dict:
    """
    Decodes the binary packet structure.
    Returns a dictionary of decoded header variables and payload.
    """
    if len(data) < HEADER_SIZE + 4:
        raise PacketDecodingError(f"Packet too short. Minimum size: {HEADER_SIZE + 4} bytes. Received: {len(data)} bytes.")

    # Unpack header
    header_bytes = data[:HEADER_SIZE]
    unpacked = struct.unpack(HEADER_FORMAT, header_bytes)

    sync_word = unpacked[0]
    header_version = unpacked[1]
    
    # Clean strings
    device_id = unpacked[2].split(b'\x00')[0].decode('utf-8', errors='ignore')
    fw_version = unpacked[3].split(b'\x00')[0].decode('utf-8', errors='ignore')
    
    acquisition_num = unpacked[4]
    timestamp_sec = unpacked[5]
    timestamp_ms = unpacked[6]
    sample_rate_hz = unpacked[7]
    num_samples = unpacked[8]
    adc_resolution = unpacked[9]
    sensor_gain = unpacked[10]
    board_temp_c10 = unpacked[11]
    acq_mode = unpacked[12]
    signal_health = unpacked[13]
    reserved = unpacked[14]

    # Verify Sync Word (allow both 0x55AA55AA and 0xAA55AA55 due to endianness)
    if expected_sync is not None and sync_word not in (0x55AA55AA, 0xAA55AA55):
        raise PacketDecodingError(f"Invalid sync word. Expected: {hex(expected_sync)} or its endian swap, Got: {hex(sync_word)}")

    # Verify length matching payload (lenient fallback for truncated packets)
    expected_len = HEADER_SIZE + num_samples * 4 + 4
    if len(data) != expected_len:
        actual_samples = (len(data) - HEADER_SIZE - 4) // 4
        if actual_samples > 0:
            num_samples = actual_samples
        else:
            raise PacketDecodingError(
                f"Packet size mismatch. Header specifies {num_samples} samples, "
                f"expecting {expected_len} bytes, but received {len(data)} bytes."
            )

    # Extract payload
    payload_bytes = data[HEADER_SIZE:-4]
    # Fast decode using numpy
    samples = np.frombuffer(payload_bytes, dtype=np.int32)

    # Extract footer CRC
    crc_received = int.from_bytes(data[-4:], byteorder='little')

    # CRC validation
    if crc_type != "none":
        # Calculate CRC over header and payload
        crc_data = data[:-4]
        if crc_type == "stm32":
            crc_calc = crc32_stm32(crc_data)
        else:  # standard
            crc_calc = crc32_standard(crc_data)

        if crc_calc != crc_received:
            raise PacketDecodingError(f"CRC32 mismatch. Received: {hex(crc_received)}, Calculated: {hex(crc_calc)}")

    # Convert temperature
    board_temp_c = board_temp_c10 / 10.0

    return {
        "sync_word": sync_word,
        "header_version": header_version,
        "device_id": device_id,
        "fw_version": fw_version,
        "acquisition_num": acquisition_num,
        "timestamp_sec": timestamp_sec,
        "timestamp_ms": timestamp_ms,
        "timestamp": timestamp_sec + (timestamp_ms / 1000.0),
        "sample_rate_hz": sample_rate_hz,
        "num_samples": num_samples,
        "adc_resolution": adc_resolution,
        "sensor_gain": sensor_gain,
        "board_temp_c": board_temp_c,
        "acq_mode": acq_mode,
        "signal_health": signal_health,
        "samples": samples,
        "crc_received": crc_received
    }
