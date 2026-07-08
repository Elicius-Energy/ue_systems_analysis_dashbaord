import os
import json
import csv
import numpy as np
from .database import save_packet_to_db, init_db

try:
    import h5py
    H5PY_AVAILABLE = True
except ImportError:
    H5PY_AVAILABLE = False

try:
    import scipy.io as sio
    SCIPY_IO_AVAILABLE = True
except ImportError:
    SCIPY_IO_AVAILABLE = False

class Recorder:
    def __init__(self, db_path: str):
        self.db_path = db_path
        init_db(self.db_path)
        self.recording_session_id = None
        self.is_recording = False

    def start_recording(self, session_id: str):
        self.recording_session_id = session_id
        self.is_recording = True

    def stop_recording(self):
        self.is_recording = False
        self.recording_session_id = None

    def record_packet(self, packet: dict, stats: dict):
        """
        If recording is active, records the packet to the SQLite database.
        """
        if self.is_recording and self.recording_session_id:
            save_packet_to_db(self.db_path, self.recording_session_id, packet, stats)

def save_to_csv(filepath: str, packet: dict, stats: dict):
    """
    Saves a single packet's info and samples to a CSV file.
    """
    with open(filepath, mode='w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        # Write metadata
        writer.writerow(["# Device ID", packet["device_id"]])
        writer.writerow(["# Acquisition Num", packet["acquisition_num"]])
        writer.writerow(["# Sample Rate (Hz)", packet["sample_rate_hz"]])
        writer.writerow(["# Number of Samples", packet["num_samples"]])
        writer.writerow(["# Temp (C)", packet["board_temp_c"]])
        writer.writerow(["# Signal Health", packet["signal_health"]])
        writer.writerow(["# Timestamp", packet["timestamp"]])
        writer.writerow(["# RMS", stats["rms"]])
        writer.writerow(["# Peak", stats["peak"]])
        writer.writerow(["# Crest Factor", stats["crest_factor"]])
        writer.writerow(["# Kurtosis", stats["kurtosis"]])
        writer.writerow([])
        # Write headers
        writer.writerow(["Index", "Raw_Sample"])
        # Write samples
        for i, val in enumerate(packet["samples"]):
            writer.writerow([i, val])

def save_to_json(filepath: str, packet: dict, stats: dict):
    """
    Saves packet details and samples list as a JSON file.
    """
    data = {
        "metadata": {
            "device_id": packet["device_id"],
            "fw_version": packet["fw_version"],
            "acquisition_num": packet["acquisition_num"],
            "timestamp": packet["timestamp"],
            "sample_rate_hz": packet["sample_rate_hz"],
            "num_samples": int(packet["num_samples"]),
            "adc_resolution": packet["adc_resolution"],
            "sensor_gain": packet["sensor_gain"],
            "board_temp_c": packet["board_temp_c"],
            "acq_mode": packet["acq_mode"],
            "signal_health": packet["signal_health"]
        },
        "statistics": {k: float(v) for k, v in stats.items() if isinstance(v, (int, float, np.number))},
        "samples": packet["samples"].tolist()
    }
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)

def save_to_binary(filepath: str, raw_data_bytes: bytes):
    """
    Saves the original binary payload exactly as received.
    """
    with open(filepath, 'wb') as f:
        f.write(raw_data_bytes)

def save_to_mat(filepath: str, packet: dict, stats: dict) -> bool:
    """
    Saves as MATLAB .mat file using scipy.
    """
    if not SCIPY_IO_AVAILABLE:
        return False
    
    mat_dict = {
        "device_id": packet["device_id"],
        "fw_version": packet["fw_version"],
        "acquisition_num": packet["acquisition_num"],
        "timestamp": packet["timestamp"],
        "sample_rate_hz": packet["sample_rate_hz"],
        "board_temp_c": packet["board_temp_c"],
        "signal_health": packet["signal_health"],
        "samples": packet["samples"],
        "rms": stats["rms"],
        "peak": stats["peak"],
        "crest_factor": stats["crest_factor"]
    }
    sio.savemat(filepath, mat_dict)
    return True

def save_to_hdf5(filepath: str, packet: dict, stats: dict) -> bool:
    """
    Saves as HDF5 file using h5py.
    """
    if not H5PY_AVAILABLE:
        return False

    with h5py.File(filepath, 'w') as f:
        # Save samples dataset
        ds = f.create_dataset("samples", data=packet["samples"], compression="gzip")
        
        # Save header parameters as group attributes
        meta = f.create_group("metadata")
        meta.attrs["device_id"] = packet["device_id"]
        meta.attrs["fw_version"] = packet["fw_version"]
        meta.attrs["acquisition_num"] = packet["acquisition_num"]
        meta.attrs["timestamp"] = packet["timestamp"]
        meta.attrs["sample_rate_hz"] = packet["sample_rate_hz"]
        meta.attrs["board_temp_c"] = packet["board_temp_c"]
        meta.attrs["signal_health"] = packet["signal_health"]
        
        # Save statistics group
        stat_group = f.create_group("statistics")
        for k, v in stats.items():
            if isinstance(v, (int, float, np.number)):
                stat_group.attrs[k] = float(v)
                
    return True
