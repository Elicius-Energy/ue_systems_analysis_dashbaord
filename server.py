import asyncio
import json
import logging
import io
import wave
import struct as pystruct
import time
from collections import deque

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, File, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse
import paho.mqtt.client as mqtt
import numpy as np
from scipy.io import wavfile

# Adjust imports from local modules
from VibrationAnalyzer.packet_decoder import decode_packet, PacketDecodingError
from VibrationAnalyzer.fft_processor import compute_fft, SpectralAverager
from VibrationAnalyzer.signal_processing import calculate_statistics
from VibrationAnalyzer.bearing_analysis import calculate_bearing_frequencies
from VibrationAnalyzer.config import (
    DEFAULT_ACCEL_SCALE, DEFAULT_CRC_TYPE,
    DEFAULT_RPM, DEFAULT_BALLS, DEFAULT_BALL_DIAMETER,
    DEFAULT_PITCH_DIAMETER, DEFAULT_CONTACT_ANGLE
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("VibrationAnalyzer.Server")

app = FastAPI()

# Mount a static directory to serve HTML/JS/CSS
import os
static_dir = os.path.join(os.path.dirname(__file__), "frontend")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# ──────────────────────────────────────────────────────────────
# Configuration — mutable at runtime via WebSocket commands
# ──────────────────────────────────────────────────────────────
MQTT_BROKER = "node.kaatru.org"
MQTT_PORT = 1883
MQTT_TOPIC = "uesystem/VIBMON-00000001/data"
DB_REF = 1e-6

class DSPConfig:
    """Mutable DSP configuration shared across connections."""
    def __init__(self):
        self.fft_size = 4096
        self.window_name = "Hanning"
        self.avg_mode = "none"
        self.avg_size = 10
        self.avg_alpha = 0.2

dsp_cfg = DSPConfig()
averager = SpectralAverager(mode="none")

# ──────────────────────────────────────────────────────────────
# Waterfall History — ring buffer of recent FFT frames
# ──────────────────────────────────────────────────────────────
WATERFALL_DEPTH = 50
waterfall_history = deque(maxlen=WATERFALL_DEPTH)

# ──────────────────────────────────────────────────────────────
# WAV Recording — accumulates raw g-scaled samples
# ──────────────────────────────────────────────────────────────
class WAVRecorder:
    def __init__(self):
        self.recording = False
        self.samples = []
        self.sample_rate = 48000  # will be updated from packet
        self.start_time = 0

    def start(self):
        self.recording = True
        self.samples = []
        self.start_time = time.time()
        logger.info("WAV recording started")

    def stop(self):
        self.recording = False
        logger.info(f"WAV recording stopped. {len(self.samples)} samples captured.")

    def append(self, g_samples: np.ndarray, fs: int):
        if self.recording:
            self.sample_rate = fs
            self.samples.extend(g_samples.tolist())

    def to_wav_bytes(self) -> bytes:
        """Export accumulated samples as a WAV file in memory."""
        if not self.samples:
            return b""
        buf = io.BytesIO()
        # Normalize to 16-bit PCM range
        arr = np.array(self.samples, dtype=np.float64)
        if np.max(np.abs(arr)) > 0:
            arr = arr / np.max(np.abs(arr))  # normalize to [-1, 1]
        pcm = np.clip(arr * 32767, -32768, 32767).astype(np.int16)

        with wave.open(buf, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(int(self.sample_rate))
            wf.writeframes(pcm.tobytes())
        buf.seek(0)
        return buf.read()

    @property
    def duration_sec(self):
        if self.sample_rate > 0 and self.samples:
            return len(self.samples) / self.sample_rate
        return 0.0

wav_recorder = WAVRecorder()

offline_buffer = {
    "samples": np.array([]),
    "fs": 0
}

# ──────────────────────────────────────────────────────────────
# WebSocket Connection Manager
# ──────────────────────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.error(f"Failed to send to client: {e}")

manager = ConnectionManager()

# We need the event loop for MQTT to broadcast asynchronously
global_loop = None

# ──────────────────────────────────────────────────────────────
# MQTT Callbacks
# ──────────────────────────────────────────────────────────────
def on_mqtt_connect(client, userdata, flags, rc):
    logger.info("Connected to MQTT Broker!")
    client.subscribe(MQTT_TOPIC)

def on_mqtt_message(client, userdata, msg):
    logger.info(f"Received {len(msg.payload)} bytes from {msg.topic}")

    try:
        packet = decode_packet(msg.payload, crc_type=DEFAULT_CRC_TYPE)

        samples = packet["samples"]
        fs = packet["sample_rate_hz"]

        n_samples = len(samples)
        fft_size = dsp_cfg.fft_size

        if n_samples > fft_size:
            dsp_samples = samples[:fft_size]
        else:
            dsp_samples = samples

        g_samples = dsp_samples * DEFAULT_ACCEL_SCALE

        # Remove DC offset (mean) before FFT to avoid massive 0 Hz spike
        g_samples_ac = g_samples - np.mean(g_samples)

        # Record to WAV if active (use original g_samples with DC for accurate waveform)
        wav_recorder.append(g_samples, fs)

        # Compute FFT with current config (use AC-coupled signal)
        pad_len = fft_size if fft_size > len(dsp_samples) else None
        freqs, mags = compute_fft(g_samples_ac, fs, dsp_cfg.window_name, zero_padding_len=pad_len)

        mags_avg = averager.update(mags)

        # Full statistics
        stats = calculate_statistics(samples, fs, DEFAULT_ACCEL_SCALE)

        # Convert magnitudes to dB
        with np.errstate(divide='ignore'):
            mags_db = 20 * np.log10(mags_avg / DB_REF)
        mags_db[np.isinf(mags_db) | np.isnan(mags_db)] = -100.0

        # Store in waterfall history
        # Subsample for waterfall storage
        wf_step = max(1, len(mags_db) // 500)
        waterfall_history.append(mags_db[::wf_step].tolist())

        # Subsample for WebSocket transmission
        if len(g_samples) > 2000:
            step = len(g_samples) // 2000
            t_plot = g_samples[::step].tolist()
        else:
            t_plot = g_samples.tolist()

        if len(freqs) > 16384:
            step = len(freqs) // 16384
            f_plot = freqs[::step].tolist()
            m_plot = mags_db[::step].tolist()
        else:
            f_plot = freqs.tolist()
            m_plot = mags_db.tolist()

        # Build waterfall data (list of lists)
        wf_data = list(waterfall_history)

        payload = {
            "type": "data",
            "acq_num": packet.get("acquisition_num", 0),
            "fs": fs,
            "time_data": t_plot,
            "freq_axis": f_plot,
            "mag_db": m_plot,
            "waterfall": wf_data,
            "stats": stats,
            "wav_recording": wav_recorder.recording,
            "wav_duration": round(wav_recorder.duration_sec, 1),
            "raw_audio": g_samples_ac.tolist()
        }

        if global_loop is not None and manager.active_connections:
            asyncio.run_coroutine_threadsafe(manager.broadcast(json.dumps(payload)), global_loop)

    except PacketDecodingError as pde:
        logger.error(f"Packet Error: {pde}")
    except Exception as e:
        logger.error(f"DSP Error: {e}", exc_info=True)


# ──────────────────────────────────────────────────────────────
# Command Handlers
# ──────────────────────────────────────────────────────────────
def handle_command(cmd_data: dict):
    """Handle configuration commands from frontend."""
    cmd = cmd_data.get("cmd", "")

    if cmd == "set_fft_size":
        val = int(cmd_data.get("value", 4096))
        if val in [1024, 2048, 4096, 8192, 16384, 32768]:
            dsp_cfg.fft_size = val
            averager.reset()
            waterfall_history.clear()
            logger.info(f"FFT size set to {val}")

    elif cmd == "set_window":
        val = cmd_data.get("value", "Hanning")
        dsp_cfg.window_name = val
        averager.reset()
        logger.info(f"Window function set to {val}")

    elif cmd == "set_averaging":
        mode = cmd_data.get("mode", "none")
        size = int(cmd_data.get("size", 10))
        alpha = float(cmd_data.get("alpha", 0.2))
        dsp_cfg.avg_mode = mode
        dsp_cfg.avg_size = size
        dsp_cfg.avg_alpha = alpha
        averager.set_mode(mode)
        averager.size = size
        averager.alpha = alpha
        logger.info(f"Averaging set to {mode}")

    elif cmd == "wav_start":
        wav_recorder.start()
        return {"type": "wav_status", "recording": True, "duration": 0.0}

    elif cmd == "wav_stop":
        wav_recorder.stop()
        return {"type": "wav_status", "recording": False, "duration": round(wav_recorder.duration_sec, 1)}

    elif cmd == "calc_bearing":
        rpm = float(cmd_data.get("rpm", DEFAULT_RPM))
        balls = int(cmd_data.get("balls", DEFAULT_BALLS))
        ball_dia = float(cmd_data.get("ball_diameter", DEFAULT_BALL_DIAMETER))
        pitch_dia = float(cmd_data.get("pitch_diameter", DEFAULT_PITCH_DIAMETER))
        contact_angle = float(cmd_data.get("contact_angle", DEFAULT_CONTACT_ANGLE))
        result = calculate_bearing_frequencies(rpm, balls, ball_dia, pitch_dia, contact_angle)
        return {"type": "bearing_result", "data": result}
        
    elif cmd == "playback_seek":
        time_sec = float(cmd_data.get("time", 0.0))
        if offline_buffer["samples"].size == 0 or offline_buffer["fs"] == 0:
            return None
            
        fs = offline_buffer["fs"]
        start_idx = int(time_sec * fs)
        fft_size = dsp_cfg.fft_size
        
        # Slicing the buffer for the requested time
        samples = offline_buffer["samples"]
        if start_idx >= len(samples):
            return None
            
        end_idx = min(start_idx + fft_size, len(samples))
        dsp_samples = samples[start_idx:end_idx]
        
        g_samples = dsp_samples * DEFAULT_ACCEL_SCALE
        g_samples_ac = g_samples - np.mean(g_samples)
        
        pad_len = fft_size if fft_size > len(dsp_samples) else None
        freqs, mags = compute_fft(g_samples_ac, fs, dsp_cfg.window_name, zero_padding_len=pad_len)
        
        # Calculate stats on this specific chunk
        stats = calculate_statistics(dsp_samples, fs, DEFAULT_ACCEL_SCALE)
        
        # Subsample for plot
        if len(g_samples) > 2000:
            step = len(g_samples) // 2000
            t_plot = g_samples[::step].tolist()
        else:
            t_plot = g_samples.tolist()

        if len(freqs) > 16384:
            step = len(freqs) // 16384
            f_plot = freqs[::step].tolist()
            m_plot = mags[::step]
        else:
            f_plot = freqs.tolist()
            m_plot = mags
            
        # Convert to dB
        with np.errstate(divide='ignore'):
            m_db = 20 * np.log10(m_plot / DB_REF)
        m_db[np.isinf(m_db) | np.isnan(m_db)] = -100.0
        
        payload = {
            "type": "offline_data",
            "acq_num": f"T={time_sec:.2f}s",
            "fs": int(fs),
            "time_data": t_plot,
            "freq_axis": f_plot,
            "mag_db": m_db.tolist(),
            "waterfall": [],
            "stats": stats,
            "wav_recording": False,
            "wav_duration": 0,
            "raw_audio": [] 
        }
        
        return payload


# ──────────────────────────────────────────────────────────────
# FastAPI Endpoints
# ──────────────────────────────────────────────────────────────
@app.on_event("startup")
async def startup_event():
    global global_loop
    global_loop = asyncio.get_running_loop()

    logger.info("Starting MQTT Client...")
    app.state.mqtt_client = mqtt.Client()
    app.state.mqtt_client.on_connect = on_mqtt_connect
    app.state.mqtt_client.on_message = on_mqtt_message

    app.state.mqtt_client.connect_async(MQTT_BROKER, MQTT_PORT, keepalive=60)
    app.state.mqtt_client.loop_start()

@app.on_event("shutdown")
async def shutdown_event():
    app.state.mqtt_client.loop_stop()
    app.state.mqtt_client.disconnect()

@app.get("/")
async def get():
    with open(os.path.join(static_dir, "index.html"), "r", encoding="utf-8") as f:
        html = f.read()
    return HTMLResponse(html)

@app.get("/download_wav")
async def download_wav():
    """Download the accumulated WAV recording."""
    wav_bytes = wav_recorder.to_wav_bytes()
    if not wav_bytes:
        return HTMLResponse("<p>No recording data available.</p>", status_code=404)
    
    buf = io.BytesIO(wav_bytes)
    filename = f"vibration_{int(time.time())}.wav"
    return StreamingResponse(
        buf,
        media_type="audio/wav",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.post("/upload_wav")
async def upload_wav(file: UploadFile = File(...)):
    """Process an uploaded WAV file for offline playback."""
    content = await file.read()
    try:
        fs, samples = wavfile.read(io.BytesIO(content))
    except Exception as e:
        return {"error": f"Failed to parse WAV file: {str(e)}"}
        
    # If stereo, take first channel
    if len(samples.shape) > 1:
        samples = samples[:, 0]
        
    offline_buffer["samples"] = samples
    offline_buffer["fs"] = fs
    
    duration = len(samples) / fs
    
    payload = {
        "type": "playback_init",
        "duration": duration,
        "fs": int(fs)
    }
    return payload

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                cmd_data = json.loads(raw)
                response = handle_command(cmd_data)
                if response:
                    await websocket.send_text(json.dumps(response))
            except json.JSONDecodeError:
                pass  # Ignore non-JSON messages (heartbeats, etc.)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
