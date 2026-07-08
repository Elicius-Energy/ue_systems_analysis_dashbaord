import sqlite3
import numpy as np
import json
import zlib

def init_db(db_path: str):
    """
    Initializes the SQLite database tables.
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Sessions table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY,
        start_time REAL,
        description TEXT
    )
    """)
    
    # Packets table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS packets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT,
        device_id TEXT,
        acquisition_num INTEGER,
        timestamp REAL,
        sample_rate_hz INTEGER,
        num_samples INTEGER,
        board_temp REAL,
        signal_health INTEGER,
        adc_resolution INTEGER,
        sensor_gain INTEGER,
        acq_mode INTEGER,
        rms REAL,
        peak REAL,
        crest_factor REAL,
        kurtosis REAL,
        samples_blob BLOB,
        FOREIGN KEY (session_id) REFERENCES sessions(session_id)
    )
    """)
    
    conn.commit()
    conn.close()

def save_packet_to_db(db_path: str, session_id: str, packet: dict, stats: dict) -> int:
    """
    Saves a decoded packet and its statistics into the database.
    Compresses samples before saving as BLOB.
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Ensure session exists
    cursor.execute("INSERT OR IGNORE INTO sessions (session_id, start_time, description) VALUES (?, ?, ?)",
                   (session_id, packet["timestamp"], f"Recording Session {session_id}"))
    
    # Compress samples to save space
    samples_bytes = packet["samples"].tobytes()
    compressed_samples = zlib.compress(samples_bytes)
    
    cursor.execute("""
    INSERT INTO packets (
        session_id, device_id, acquisition_num, timestamp, sample_rate_hz, num_samples,
        board_temp, signal_health, adc_resolution, sensor_gain, acq_mode,
        rms, peak, crest_factor, kurtosis, samples_blob
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        session_id,
        packet["device_id"],
        packet["acquisition_num"],
        packet["timestamp"],
        packet["sample_rate_hz"],
        packet["num_samples"],
        packet["board_temp_c"],
        packet["signal_health"],
        packet["adc_resolution"],
        packet["sensor_gain"],
        packet["acq_mode"],
        stats["rms"],
        stats["peak"],
        stats["crest_factor"],
        stats["kurtosis"],
        compressed_samples
    ))
    
    last_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return last_id

def load_packets_from_db(db_path: str, session_id: str) -> list[dict]:
    """
    Loads all packets for a given session. Decompresses samples.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM packets WHERE session_id = ? ORDER BY timestamp ASC", (session_id,))
    rows = cursor.fetchall()
    
    packets = []
    for row in rows:
        compressed_samples = row["samples_blob"]
        samples_bytes = zlib.decompress(compressed_samples)
        samples = np.frombuffer(samples_bytes, dtype=np.int32)
        
        # Build packet format compatible with decoder output
        packets.append({
            "device_id": row["device_id"],
            "acquisition_num": row["acquisition_num"],
            "timestamp": row["timestamp"],
            "timestamp_sec": int(row["timestamp"]),
            "timestamp_ms": int((row["timestamp"] % 1) * 1000),
            "sample_rate_hz": row["sample_rate_hz"],
            "num_samples": row["num_samples"],
            "board_temp_c": row["board_temp"],
            "signal_health": row["signal_health"],
            "adc_resolution": row["adc_resolution"],
            "sensor_gain": row["sensor_gain"],
            "acq_mode": row["acq_mode"],
            "samples": samples,
            "stats": {
                "rms": row["rms"],
                "peak": row["peak"],
                "crest_factor": row["crest_factor"],
                "kurtosis": row["kurtosis"]
            }
        })
        
    conn.close()
    return packets

def get_all_sessions(db_path: str) -> list[dict]:
    """
    Retrieves metadata for all sessions in database.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT s.session_id, s.start_time, s.description, COUNT(p.id) as packet_count FROM sessions s LEFT JOIN packets p ON s.session_id = p.session_id GROUP BY s.session_id ORDER BY s.start_time DESC")
    rows = cursor.fetchall()
    sessions = [dict(row) for row in rows]
    conn.close()
    return sessions
