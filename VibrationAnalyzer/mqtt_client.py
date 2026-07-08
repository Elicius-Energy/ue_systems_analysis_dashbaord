import time
import logging
from PySide6.QtCore import QObject, Signal
import paho.mqtt.client as mqtt

logger = logging.getLogger("VibrationAnalyzer.MQTTClient")


class MQTTClientWrapper(QObject):
    # Signals for GUI interaction
    sig_connected = Signal()
    sig_disconnected = Signal()
    sig_packet_received = Signal(bytes)  # Emits raw bytes of packet
    sig_stats_updated = Signal(dict)    # Emits statistics dictionary

    def __init__(self, broker: str = "node.kaatru.org", port: int = 1883, topic: str = "uesystem/VIBMON-00000001/data"):
        super().__init__()
        self.broker = broker
        self.port = port
        self.topic = topic
        
        self.client = None
        self.is_connected = False
        
        # Statistics
        self.packet_counter = 0
        self.last_acq_num = None
        self.packet_loss = 0
        self.total_bytes = 0
        self.start_time = time.time()
        self.latency_sum = 0.0
        self.latency_count = 0
        
        # Throughput helper variables
        self.last_stats_time = time.time()
        self.bytes_in_last_sec = 0

    def connect_broker(self, username: str = None, password: str = None):
        """
        Initializes the MQTT client and connects asynchronously.
        """
        # Paho MQTT v1.6 compatibility
        self.client = mqtt.Client()
        
        if username and password:
            self.client.username_pw_set(username, password)
            
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        
        try:
            logger.info(f"Connecting asynchronously to MQTT broker {self.broker}:{self.port} on topic {self.topic}...")
            self.client.connect_async(self.broker, self.port, keepalive=60)
            self.client.loop_start()
        except Exception as e:
            logger.error(f"MQTT async connection failed to start: {e}")
            self.sig_disconnected.emit()

    def disconnect_broker(self):
        """
        Stops the loop and disconnects from the broker.
        """
        logger.info("Disconnecting from MQTT broker...")
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
        self.is_connected = False
        self.sig_disconnected.emit()

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self.is_connected = True
            logger.info(f"MQTT connected successfully. Subscribing to topic: {self.topic}")
            self.client.subscribe(self.topic)
            self.sig_connected.emit()
            self.start_time = time.time()
            self.last_stats_time = time.time()
            self.bytes_in_last_sec = 0
        else:
            logger.error(f"MQTT Connection failed with code {rc}")
            self.is_connected = False
            self.sig_disconnected.emit()

    def _on_disconnect(self, client, userdata, rc):
        logger.warning(f"MQTT disconnected from broker with code: {rc}")
        self.is_connected = False
        self.sig_disconnected.emit()

    def _on_message(self, client, userdata, msg):
        raw_bytes = msg.payload
        packet_len = len(raw_bytes)
        logger.info(f"Received MQTT message on topic {msg.topic}: {packet_len} bytes")
        
        self.packet_counter += 1
        self.total_bytes += packet_len
        self.bytes_in_last_sec += packet_len
        
        # Calculate stats periodically (e.g. every 1 sec)
        now = time.time()
        time_elapsed = now - self.last_stats_time
        if time_elapsed >= 1.0:
            throughput_kb = (self.bytes_in_last_sec / 1024.0) / time_elapsed
            avg_latency = (self.latency_sum / self.latency_count) * 1000.0 if self.latency_count > 0 else 0.0
            
            stats = {
                "packet_counter": self.packet_counter,
                "packet_loss": self.packet_loss,
                "throughput_kbs": throughput_kb,
                "latency_ms": avg_latency
            }
            self.sig_stats_updated.emit(stats)
            
            # Reset sliding metrics
            self.bytes_in_last_sec = 0
            self.last_stats_time = now
            self.latency_sum = 0.0
            self.latency_count = 0

        # Emit raw packet to worker/GUI
        self.sig_packet_received.emit(raw_bytes)

    def track_packet_loss_and_latency(self, acq_num: int, packet_timestamp: float):
        """
        Called by the decoder/processor to track sequence packet loss and telemetry latency.
        """
        # Packet Loss
        if self.last_acq_num is not None:
            diff = acq_num - self.last_acq_num - 1
            if diff > 0:
                self.packet_loss += diff
        self.last_acq_num = acq_num

        # Latency (Server time vs ESP32 timestamp)
        # Note: ONLY valid if computer and ESP32 clocks are synchronized.
        local_now = time.time()
        latency = local_now - packet_timestamp
        if 0 <= latency < 60:  # Ignore extreme time differences
            self.latency_sum += latency
            self.latency_count += 1
