import asyncio
import json
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import paho.mqtt.client as mqtt
import numpy as np

# Adjust imports from local modules
from VibrationAnalyzer.packet_decoder import decode_packet, PacketDecodingError
from VibrationAnalyzer.fft_processor import compute_fft, SpectralAverager
from VibrationAnalyzer.signal_processing import calculate_statistics
from VibrationAnalyzer.config import DEFAULT_ACCEL_SCALE, DEFAULT_CRC_TYPE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("VibrationAnalyzer.Server")

app = FastAPI()

# Mount a static directory to serve HTML/JS/CSS
import os
static_dir = os.path.join(os.path.dirname(__file__), "frontend")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Configuration
MQTT_BROKER = "node.kaatru.org"
MQTT_PORT = 1883
MQTT_TOPIC = "uesystem/VIBMON-00000001/data"
DB_REF = 1e-6
FFT_SIZE = 4096
WINDOW_NAME = "Hanning"

averager = SpectralAverager(mode="none") # No averaging by default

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
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.error(f"Failed to send to client: {e}")

manager = ConnectionManager()

# We need the event loop for MQTT to broadcast asynchronously
global_loop = None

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
        if n_samples > FFT_SIZE:
            dsp_samples = samples[:FFT_SIZE]
        else:
            dsp_samples = samples
            
        g_samples = dsp_samples * DEFAULT_ACCEL_SCALE
        
        pad_len = FFT_SIZE if FFT_SIZE > len(dsp_samples) else None
        freqs, mags = compute_fft(g_samples, fs, WINDOW_NAME, zero_padding_len=pad_len)
        
        mags_avg = averager.update(mags)
        
        stats = calculate_statistics(samples, fs, DEFAULT_ACCEL_SCALE)
        
        # Convert magnitudes to dB
        with np.errstate(divide='ignore'):
            mags_db = 20 * np.log10(mags_avg / DB_REF)
        mags_db[np.isinf(mags_db) | np.isnan(mags_db)] = -100.0

        # Subsample to keep JSON size reasonable for WebSocket
        if len(g_samples) > 2000:
            step = len(g_samples) // 2000
            t_plot = g_samples[::step].tolist()
        else:
            t_plot = g_samples.tolist()
            
        if len(freqs) > 2000:
            step = len(freqs) // 2000
            f_plot = freqs[::step].tolist()
            m_plot = mags_db[::step].tolist()
        else:
            f_plot = freqs.tolist()
            m_plot = mags_db.tolist()
            
        payload = {
            "type": "data",
            "time_data": t_plot,
            "freq_axis": f_plot,
            "mag_db": m_plot,
            "stats": stats,
            "fs": fs,
            "acq_num": packet.get("acquisition_num", 0)
        }
        
        if global_loop is not None and manager.active_connections:
            asyncio.run_coroutine_threadsafe(manager.broadcast(json.dumps(payload)), global_loop)
            
    except PacketDecodingError as pde:
        logger.error(f"Packet Error: {pde}")
    except Exception as e:
        logger.error(f"DSP Error: {e}")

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

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
