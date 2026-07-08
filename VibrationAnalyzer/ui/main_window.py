import os
import time
import logging
import numpy as np
import pyqtgraph as pg

logger = logging.getLogger("VibrationAnalyzer.MainWindow")
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QTabWidget, QToolBar, QLabel, QComboBox, 
                               QPushButton, QStatusBar, QFileDialog, QMessageBox,
                               QSplitter, QInputDialog)
from PySide6.QtCore import Slot, Signal, QThread, Qt
from PySide6.QtGui import QIcon, QColor

from ..config import (DEFAULT_MQTT_BROKER, DEFAULT_MQTT_PORT, DEFAULT_MQTT_TOPIC,
                      DEFAULT_ACCEL_SCALE, DEFAULT_CRC_TYPE, DEFAULT_DB_PATH,
                      FFT_SIZES, WINDOW_FUNCTIONS, FFT_AVERAGES)
from ..packet_decoder import decode_packet, PacketDecodingError
from ..fft_processor import compute_fft, SpectralAverager
from ..signal_processing import calculate_statistics
from ..mqtt_client import MQTTClientWrapper
from ..replay import ReplayThread
from ..recorder import Recorder, save_to_csv, save_to_json, save_to_mat, save_to_hdf5, save_to_binary
from ..export import export_plot_to_file, generate_pdf_report

from .fft_tab import FftTab
from .waveform_tab import WaveformTab
from .dual_tab import DualTab
from .waterfall_tab import WaterfallTab
from .parameter_tab import ParameterTab
from .dialogs import MqttSettingsDialog, SettingsDialog, ExportDialog
from ..widgets.cursor_controls import CursorControlsWidget
from ..widgets.bearing_widget import BearingWidget

class DspWorker(QThread):
    """
    Background worker thread to perform CPU-intensive DSP operations
    (FFT, Windowing, Averaging, Statistics) without blocking the UI.
    """
    sig_dsp_finished = Signal(dict)
    sig_error = Signal(str)

    def __init__(self, averager: SpectralAverager):
        super().__init__()
        self.raw_data = None
        self.scale_g = DEFAULT_ACCEL_SCALE
        self.crc_type = DEFAULT_CRC_TYPE
        self.fft_size = 4096
        self.window_name = "Hanning"
        self.averager = averager

    def set_data(self, raw_data: bytes, scale_g: float, crc_type: str, fft_size: int, window_name: str):
        self.raw_data = raw_data
        self.scale_g = scale_g
        self.crc_type = crc_type
        self.fft_size = fft_size
        self.window_name = window_name

    def run(self):
        if not self.raw_data:
            return
            
        try:
            # 1. Decode Binary Packet
            packet = decode_packet(self.raw_data, crc_type=self.crc_type)
            
            # Extract parameters
            samples = packet["samples"]
            fs = packet["sample_rate_hz"]
            
            # Apply dynamic FFT size (truncate or zero-pad samples)
            n_samples = len(samples)
            if n_samples > self.fft_size:
                dsp_samples = samples[:self.fft_size]
            else:
                dsp_samples = samples
                
            # Convert raw to g for FFT
            g_samples = dsp_samples * self.scale_g
            
            # 2. Compute FFT
            # Pad with zeros if fft_size is larger than num_samples
            pad_len = self.fft_size if self.fft_size > len(dsp_samples) else None
            freqs, mags = compute_fft(g_samples, fs, self.window_name, zero_padding_len=pad_len)
            
            # Apply spectral averaging
            mags_avg = self.averager.update(mags)
            
            # 3. Calculate statistics over the original payload length
            stats = calculate_statistics(samples, fs, self.scale_g)
            
            # Emit results
            result = {
                "packet": packet,
                "freqs": freqs,
                "mags_g": mags_avg,
                "stats": stats
            }
            self.sig_dsp_finished.emit(result)
            
        except PacketDecodingError as pde:
            self.sig_error.emit(f"Packet Error: {str(pde)}")
        except Exception as e:
            self.sig_error.emit(f"DSP Error: {str(e)}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Industrial Vibration Analysis Dashboard")
        self.resize(1280, 800)
        
        # Internal states
        self.mqtt_broker = DEFAULT_MQTT_BROKER
        self.mqtt_port = DEFAULT_MQTT_PORT
        self.mqtt_topic = DEFAULT_MQTT_TOPIC
        self.mqtt_user = None
        self.mqtt_pass = None
        
        self.scale_g = DEFAULT_ACCEL_SCALE
        self.crc_type = DEFAULT_CRC_TYPE
        
        self.fft_size = 4096
        self.window_name = "Hanning"
        self.average_mode = "None"
        
        self.last_processed_result = None
        self.is_running = False
        
        # Create core worker modules
        self.averager = SpectralAverager(self.average_mode)
        self.dsp_thread = DspWorker(self.averager)
        self.dsp_thread.sig_dsp_finished.connect(self._on_dsp_completed)
        self.dsp_thread.sig_error.connect(self._on_error_received)
        
        self.recorder = Recorder(DEFAULT_DB_PATH)
        self.replay_thread = None
        
        self.mqtt_client = MQTTClientWrapper(self.mqtt_broker, self.mqtt_port, self.mqtt_topic)
        self.mqtt_client.sig_connected.connect(self._on_mqtt_connected)
        self.mqtt_client.sig_disconnected.connect(self._on_mqtt_disconnected)
        self.mqtt_client.sig_packet_received.connect(self._on_raw_packet_received)
        self.mqtt_client.sig_stats_updated.connect(self._on_mqtt_stats_updated)
        
        self._init_ui()

    def _init_ui(self):
        # 1. Main Toolbar
        self.toolbar = QToolBar("Main Controls", self)
        self.addToolBar(self.toolbar)
        
        # Run / Start subscription
        self.act_run = QPushButton("▶ Run", self)
        self.act_run.setCheckable(True)
        self.act_run.clicked.connect(self._on_run_clicked)
        self.toolbar.addWidget(self.act_run)
        
        # Stop
        self.act_stop = QPushButton("■ Stop", self)
        self.act_stop.clicked.connect(self._on_stop_clicked)
        self.toolbar.addWidget(self.act_stop)
        
        self.toolbar.addSeparator()
        
        # Record button
        self.act_record = QPushButton("● Record", self)
        self.act_record.setCheckable(True)
        self.act_record.clicked.connect(self._on_record_clicked)
        self.toolbar.addWidget(self.act_record)
        
        # Replay button
        self.act_replay = QPushButton("↺ Replay", self)
        self.act_replay.clicked.connect(self._on_replay_clicked)
        self.toolbar.addWidget(self.act_replay)
        
        # Open WAV button
        self.act_open_wav = QPushButton("📂 Open WAV", self)
        self.act_open_wav.clicked.connect(self._on_open_wav_clicked)
        self.toolbar.addWidget(self.act_open_wav)
        
        self.toolbar.addSeparator()

        # FFT Combo Boxes
        self.toolbar.addWidget(QLabel(" FFT Size: "))
        self.cmb_fft_size = QComboBox(self)
        self.cmb_fft_size.addItems([str(x) for x in FFT_SIZES])
        self.cmb_fft_size.setCurrentText("4096")
        self.cmb_fft_size.currentTextChanged.connect(self._on_fft_param_changed)
        self.toolbar.addWidget(self.cmb_fft_size)

        self.toolbar.addWidget(QLabel(" Window: "))
        self.cmb_window = QComboBox(self)
        self.cmb_window.addItems(WINDOW_FUNCTIONS)
        self.cmb_window.setCurrentText("Hanning")
        self.cmb_window.currentTextChanged.connect(self._on_fft_param_changed)
        self.toolbar.addWidget(self.cmb_window)

        self.toolbar.addWidget(QLabel(" Avg: "))
        self.cmb_avg = QComboBox(self)
        self.cmb_avg.addItems(FFT_AVERAGES)
        self.cmb_avg.setCurrentText("None")
        self.cmb_avg.currentTextChanged.connect(self._on_fft_param_changed)
        self.toolbar.addWidget(self.cmb_avg)
        
        self.toolbar.addSeparator()
        
        # Dialog Action triggers
        btn_conn = QPushButton("Connection Settings", self)
        btn_conn.clicked.connect(self._open_connection_settings)
        self.toolbar.addWidget(btn_conn)
        
        btn_set = QPushButton("Calibration Settings", self)
        btn_set.clicked.connect(self._open_calibration_settings)
        self.toolbar.addWidget(btn_set)
        
        btn_export = QPushButton("Export File", self)
        btn_export.clicked.connect(self._on_export_clicked)
        self.toolbar.addWidget(btn_export)

        # Status Bar Info Labels
        self.status_conn = QLabel("Disconnected")
        self.status_conn.setStyleSheet("color: #ff3333; font-weight: bold; padding-left: 10px;")
        
        self.status_stats = QLabel("Loss: 0 | Throughput: 0.0 KB/s | Temp: -- °C")
        self.status_stats.setStyleSheet("padding-right: 15px;")
        
        self.statusBar().addPermanentWidget(self.status_conn)
        self.statusBar().addWidget(self.status_stats)

        # 2. Main Window Layout (Splitter)
        main_widget = QWidget(self)
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(5, 5, 5, 5)

        # Central layout splits Tab Widgets (Left) and Bearing Widget (Right)
        h_splitter = QSplitter(Qt.Orientation.Horizontal, main_widget)
        
        # Tabs container (Left)
        tabs_widget = QWidget(h_splitter)
        v_tabs_layout = QVBoxLayout(tabs_widget)
        v_tabs_layout.setContentsMargins(0, 0, 0, 0)
        
        self.tabs = QTabWidget(tabs_widget)
        
        # Instantiate tabs
        self.tab_fft = FftTab(self.tabs)
        self.tab_waveform = WaveformTab(self.tabs)
        self.tab_dual = DualTab(self.tabs)
        self.tab_waterfall = WaterfallTab(self.tabs)
        self.tab_parameters = ParameterTab(self.tabs)
        
        self.tabs.addTab(self.tab_fft, "FFT Spectrum")
        self.tabs.addTab(self.tab_waveform, "Time Series")
        self.tabs.addTab(self.tab_dual, "Dual Screen")
        self.tabs.addTab(self.tab_waterfall, "Waterfall 2D")
        self.tabs.addTab(self.tab_parameters, "Parameters")
        
        v_tabs_layout.addWidget(self.tabs)
        
        # Cursors panel at the bottom of the left tabs
        self.cursor_widget = CursorControlsWidget()
        v_tabs_layout.addWidget(self.cursor_widget)
        
        h_splitter.addWidget(tabs_widget)

        # Bearing Panel (Right)
        self.bearing_widget = BearingWidget()
        h_splitter.addWidget(self.bearing_widget)
        
        # Set default split weights (80% graphs, 20% bearing panel)
        h_splitter.setSizes([1000, 250])
        main_layout.addWidget(h_splitter)

        # Connect GUI widgets signals
        self._connect_ui_signals()

    def _connect_ui_signals(self):
        # Linked Cursor tracking (FFT Tab -> Bottom bar updates)
        self.tab_fft.sig_cursor_moved.connect(self.cursor_widget.update_cursor_a)
        self.tab_fft.sig_cursor_moved.connect(self.cursor_widget.update_cursor_b)
        self.tab_fft.sig_delta_updated.connect(self.cursor_widget.update_delta)

        # Linked Cursor tracking (Dual Tab -> Bottom bar updates)
        self.tab_dual.sig_cursor_moved.connect(self.cursor_widget.update_cursor_a)
        self.tab_dual.sig_cursor_moved.connect(self.cursor_widget.update_cursor_b)
        self.tab_dual.sig_delta_updated.connect(self.cursor_widget.update_delta)

        # Checkbox toggling for cursors
        self.cursor_widget.sig_cursor_a_toggled.connect(self.tab_fft.toggle_cursor_a)
        self.cursor_widget.sig_cursor_b_toggled.connect(self.tab_fft.toggle_cursor_b)
        self.cursor_widget.sig_lock_toggled.connect(self.tab_fft.toggle_lock_delta)

        self.cursor_widget.sig_cursor_a_toggled.connect(self.tab_dual.toggle_cursor_a)
        self.cursor_widget.sig_cursor_b_toggled.connect(self.tab_dual.toggle_cursor_b)

        # Harmonic Markers linking
        self.cursor_widget.sig_harmonics_toggled.connect(self.tab_fft.toggle_harmonics)
        self.cursor_widget.sig_fundamental_changed.connect(self.tab_fft.set_harmonic_fundamental)
        self.cursor_widget.sig_harmonics_color_changed.connect(self.tab_fft.set_harmonic_color)

        # Bearing side widget linking to overlays on FFT
        self.bearing_widget.sig_frequencies_updated.connect(self.tab_fft.update_bearing_frequencies)
        self.bearing_widget.sig_overlay_toggled.connect(self.tab_fft.toggle_bearing_overlay)

    # --- Actions and Event Slots ---
    @Slot()
    def _on_run_clicked(self):
        if self.act_run.isChecked():
            # Connect to MQTT
            self.statusBar().showMessage(f"Connecting to broker {self.mqtt_broker}...")
            self.mqtt_client.connect_broker(self.mqtt_user, self.mqtt_pass)
            self.is_running = True
        else:
            self._on_stop_clicked()

    @Slot()
    def _on_stop_clicked(self):
        self.act_run.setChecked(False)
        self.mqtt_client.disconnect_broker()
        
        # Stop playback if active
        if self.replay_thread and self.replay_thread.is_running:
            self.replay_thread.stop_replay()
            self.statusBar().showMessage("Replay stopped.")
            
        self.is_running = False
        self.status_conn.setText("Disconnected")
        self.status_conn.setStyleSheet("color: #ff3333; font-weight: bold; padding-left: 10px;")

    @Slot()
    def _on_record_clicked(self):
        if self.act_record.isChecked():
            # Get a session name/ID
            session_id, ok = QInputDialog.getText(self, "Start Recording", 
                                                 "Enter Recording Session Name:",
                                                 text=f"Session_{int(time.time())}")
            if ok and session_id.strip():
                self.recorder.start_recording(session_id.strip())
                self.statusBar().showMessage(f"Recording started. Session: {session_id.strip()}")
                self.act_record.setStyleSheet("background-color: #ff3333; color: white;")
            else:
                self.act_record.setChecked(False)
        else:
            self.recorder.stop_recording()
            self.statusBar().showMessage("Recording stopped.")
            self.act_record.setStyleSheet("")

    @Slot()
    def _on_replay_clicked(self):
        # Stop live MQTT first
        self._on_stop_clicked()
        
        # Let user choose SQLite session
        sessions = get_all_sessions_fallback(DEFAULT_DB_PATH)
        if not sessions:
            QMessageBox.information(self, "No Recordings", "No historical recordings found in database.")
            return

        session_list = [f"{s['session_id']} ({s['packet_count']} packets)" for s in sessions]
        chosen_session_str, ok = QInputDialog.getItem(self, "Replay Recorded Session", 
                                                      "Select Session:", session_list, 0, False)
        if ok and chosen_session_str:
            session_id = chosen_session_str.split(" (")[0]
            
            # Start Replay
            self.replay_thread = ReplayThread(DEFAULT_DB_PATH, session_id)
            self.replay_thread.sig_packet_received.connect(self._on_replayed_packet_received)
            self.replay_thread.sig_index_changed.connect(self._on_replay_index_changed)
            self.replay_thread.sig_playback_finished.connect(self._on_replay_finished)
            
            self.statusBar().showMessage(f"Playing back session {session_id}...")
            self.status_conn.setText("Replaying")
            self.status_conn.setStyleSheet("color: #ffaa00; font-weight: bold; padding-left: 10px;")
            self.replay_thread.start()

    def _on_replay_index_changed(self, current, total):
        self.statusBar().showMessage(f"Replay Progress: {current + 1} / {total} packets")

    def _on_replay_finished(self):
        self.status_conn.setText("Disconnected")
        self.status_conn.setStyleSheet("color: #ff3333; font-weight: bold; padding-left: 10px;")
        QMessageBox.information(self, "Replay Finished", "Playback has completed.")

    # --- Packet Telemetry Receivers ---
    @Slot(bytes)
    def _on_raw_packet_received(self, raw_bytes: bytes):
        """
        Receives packet over MQTT background thread. Submits to DSP background worker.
        """
        logger.info(f"Main window: Received raw packet ({len(raw_bytes)} bytes)")
        if self.dsp_thread.isRunning():
            logger.warning("Main window: DSP thread is busy. Dropping new packet to avoid lag.")
            return
            
        self.dsp_thread.set_data(
            raw_bytes, 
            scale_g=self.scale_g, 
            crc_type=self.crc_type, 
            fft_size=self.fft_size, 
            window_name=self.window_name
        )
        self.dsp_thread.start()

    @Slot(dict)
    def _on_replayed_packet_received(self, db_packet: dict):
        """
        Simulates raw packet arrival by routing pre-decoded DB packets directly to GUI.
        """
        # Formulate a result struct matching DSP worker output
        freqs, mags = compute_fft(db_packet["samples"] * self.scale_g, 
                                  db_packet["sample_rate_hz"], 
                                  self.window_name)
        mags_avg = self.averager.update(mags)
        
        result = {
            "packet": db_packet,
            "freqs": freqs,
            "mags_g": mags_avg,
            "stats": db_packet["stats"]
        }
        self._on_dsp_completed(result)

    # --- DSP Completion handler ---
    @Slot(dict)
    def _on_dsp_completed(self, result: dict):
        self.last_processed_result = result
        
        packet = result["packet"]
        freqs = result["freqs"]
        mags_g = result["mags_g"]
        stats = result["stats"]

        logger.info(f"Main window: DSP complete for packet #{packet['acquisition_num']}. Updating views.")

        # Track MQTT Stats
        self.mqtt_client.track_packet_loss_and_latency(packet["acquisition_num"], packet["timestamp"])

        # Update Graphs on Active Tab
        self.tab_fft.update_fft(freqs, mags_g)
        self.tab_waveform.update_waveform(packet["samples"], packet["sample_rate_hz"], self.scale_g)
        self.tab_waveform.update_statistics(stats)
        self.tab_dual.update_dual_views(packet["samples"], freqs, mags_g, packet["sample_rate_hz"], self.scale_g)
        self.tab_waterfall.add_spectrum(freqs, mags_g)
        self.tab_parameters.update_parameters(packet, stats)

        # Update recording database
        self.recorder.record_packet(packet, stats)

        # Update Status bar details
        self.status_stats.setText(
            f"Packet: #{packet['acquisition_num']} | Loss: {self.mqtt_client.packet_loss} | "
            f"Temp: {packet['board_temp_c']} °C | Health: {packet['signal_health']}/100"
        )

    @Slot(str)
    def _on_error_received(self, err_msg: str):
        logger.error(f"Main window: DSP or Decoding Error: {err_msg}")
        # Print error or log it in statusbar
        self.statusBar().showMessage(err_msg, 5000)

    # --- Settings Dialogs ---
    def _open_connection_settings(self):
        dlg = MqttSettingsDialog(self, self.mqtt_broker, self.mqtt_port, self.mqtt_topic)
        if dlg.exec():
            settings = dlg.get_settings()
            self.mqtt_broker = settings["broker"]
            self.mqtt_port = settings["port"]
            self.mqtt_topic = settings["topic"]
            self.mqtt_user = settings["username"]
            self.mqtt_pass = settings["password"]
            
            # Recreate MQTT Client with new settings
            self._on_stop_clicked()
            self.mqtt_client = MQTTClientWrapper(self.mqtt_broker, self.mqtt_port, self.mqtt_topic)
            self.mqtt_client.sig_connected.connect(self._on_mqtt_connected)
            self.mqtt_client.sig_disconnected.connect(self._on_mqtt_disconnected)
            self.mqtt_client.sig_packet_received.connect(self._on_raw_packet_received)
            self.mqtt_client.sig_stats_updated.connect(self._on_mqtt_stats_updated)
            self.statusBar().showMessage("MQTT Configuration updated.")

    def _open_calibration_settings(self):
        dlg = SettingsDialog(self, self.scale_g, self.crc_type)
        if dlg.exec():
            settings = dlg.get_settings()
            self.scale_g = settings["scale"]
            self.crc_type = settings["crc"]
            self.statusBar().showMessage("System calibration parameters updated.")

    @Slot()
    def _on_fft_param_changed(self):
        self.fft_size = int(self.cmb_fft_size.currentText())
        self.window_name = self.cmb_window.currentText()
        self.average_mode = self.cmb_avg.currentText()
        
        # Reset averager
        self.averager.set_mode(self.average_mode)
        self.statusBar().showMessage(f"FFT Parameters: Size {self.fft_size}, Window {self.window_name}, Average {self.average_mode}")

    # --- MQTT Callbacks ---
    def _on_mqtt_connected(self):
        self.status_conn.setText("Connected")
        self.status_conn.setStyleSheet("color: #00ffcc; font-weight: bold; padding-left: 10px;")
        self.statusBar().showMessage(f"Subscribed to topic: {self.mqtt_topic}")

    def _on_mqtt_disconnected(self):
        self.status_conn.setText("Disconnected")
        self.status_conn.setStyleSheet("color: #ff3333; font-weight: bold; padding-left: 10px;")
        self.statusBar().showMessage("MQTT disconnected from broker.")

    def _on_mqtt_stats_updated(self, stats: dict):
        loss = stats["packet_loss"]
        throughput = stats["throughput_kbs"]
        latency = stats["latency_ms"]
        self.status_stats.setText(
            f"Loss: {loss} | Throughput: {throughput:.1f} KB/s | Latency: {latency:.1f} ms"
        )

    # --- Export Features ---
    @Slot()
    def _on_export_clicked(self):
        if not self.last_processed_result:
            QMessageBox.warning(self, "Export Error", "No data acquired yet to export.")
            return

        packet = self.last_processed_result["packet"]
        stats = self.last_processed_result["stats"]
        
        # Calculate maximum duration of the current packet
        total_duration = len(packet["samples"]) / packet["sample_rate_hz"]
        
        dlg = ExportDialog(self, total_duration_sec=total_duration)
        if dlg.exec():
            ext, open_folder, is_subset, start_sec, duration_sec = dlg.get_export_settings()
            
            # File selection dialog
            filepath, _ = QFileDialog.getSaveFileName(self, "Save Export File", f"vibration_export{ext}", f"Export Format (*{ext})")
            if not filepath:
                return

            success = False
            try:
                if ext == ".csv":
                    save_to_csv(filepath, packet, stats)
                    success = True
                elif ext == ".json":
                    save_to_json(filepath, packet, stats)
                    success = True
                elif ext == ".mat":
                    success = save_to_mat(filepath, packet, stats)
                    if not success:
                        QMessageBox.warning(self, "Export Error", "scipy library not available for MATLAB export.")
                elif ext == ".h5":
                    success = save_to_hdf5(filepath, packet, stats)
                    if not success:
                        QMessageBox.warning(self, "Export Error", "h5py library not available for HDF5 export.")
                elif ext == ".bin":
                    import struct
                    from ..packet_decoder import HEADER_FORMAT
                    temp_c10 = int(packet["board_temp_c"] * 10)
                    header_bytes = struct.pack(
                        HEADER_FORMAT,
                        packet["sync_word"],
                        packet["header_version"],
                        packet["device_id"].encode('utf-8')[:16].ljust(16, b'\x00'),
                        packet["fw_version"].encode('utf-8')[:8].ljust(8, b'\x00'),
                        packet["acquisition_num"],
                        packet["timestamp_sec"],
                        packet["timestamp_ms"],
                        packet["sample_rate_hz"],
                        packet["num_samples"],
                        packet["adc_resolution"],
                        packet["sensor_gain"],
                        temp_c10,
                        packet["acq_mode"],
                        packet["signal_health"],
                        b'\x00\x00'
                    )
                    payload_bytes = packet["samples"].tobytes()
                    from ..crc import crc32_standard
                    full_p = header_bytes + payload_bytes
                    crc_val = crc32_standard(full_p)
                    footer_bytes = crc_val.to_bytes(4, byteorder='little')
                    
                    save_to_binary(filepath, full_p + footer_bytes)
                    success = True
                elif ext == ".wav":
                    from ..export import save_to_wav
                    samples = packet["samples"]
                    fs = packet["sample_rate_hz"]
                    if is_subset:
                        success = save_to_wav(filepath, samples, fs, start_sec=start_sec, duration_sec=duration_sec)
                    else:
                        success = save_to_wav(filepath, samples, fs)
                    success = True
                elif ext == ".pdf":
                    # Save FFT image first to attach or just write statistics report
                    img_path = os.path.splitext(filepath)[0] + "_spectrum.png"
                    export_plot_to_file(img_path, self.last_processed_result["freqs"], 
                                         self.last_processed_result["mags_g"], 
                                         title=f"FFT Spectrum - Device: {packet['device_id']}",
                                         xlabel="Frequency (Hz)", ylabel=f"Amplitude ({self.tab_fft.y_unit})")
                    
                    bearing_info = self.bearing_widget.get_current_bearing_frequencies()
                    success = generate_pdf_report(filepath, packet, stats, bearing_info)
                    if not success:
                        QMessageBox.information(self, "Export Info", 
                                                "ReportLab not installed. Raw text report generated instead.")
                    success = True

                if success:
                    self.statusBar().showMessage(f"Exported successfully to {os.path.basename(filepath)}")
                    if open_folder:
                        os.startfile(os.path.dirname(os.path.abspath(filepath)))
            except Exception as e:
                QMessageBox.critical(self, "Export Failed", f"An error occurred during export:\n{str(e)}")

    @Slot()
    def _on_open_wav_clicked(self):
        # Stop any active live subscriptions
        self._on_stop_clicked()
        
        filepath, _ = QFileDialog.getOpenFileName(self, "Open WAV File for Analysis", "", "WAV Audio Files (*.wav)")
        if not filepath:
            return
            
        try:
            from ..export import load_from_wav
            
            # Load WAV file
            samples, fs = load_from_wav(filepath)
            filename = os.path.basename(filepath)
            
            # Reset averaging
            self.averager.reset()
            
            # Build mock packet
            packet = {
                "sync_word": 0x55AA55AA,
                "header_version": 1,
                "device_id": f"WAV_{filename[:12]}",
                "fw_version": "v1.0-wav",
                "acquisition_num": 1,
                "timestamp_sec": int(time.time()),
                "timestamp_ms": 0,
                "timestamp": time.time(),
                "sample_rate_hz": int(fs),
                "num_samples": len(samples),
                "adc_resolution": 16,
                "sensor_gain": 1,
                "board_temp_c": 25.0,
                "acq_mode": 3,  # WAV import mode
                "signal_health": 100,
                "samples": samples
            }
            
            # Perform FFT
            freqs, mags = compute_fft(samples * self.scale_g, fs, self.window_name)
            mags_avg = self.averager.update(mags)
            
            # Compute stats
            stats = calculate_statistics(samples, fs, self.scale_g)
            
            result = {
                "packet": packet,
                "freqs": freqs,
                "mags_g": mags_avg,
                "stats": stats
            }
            
            # Populate UI views
            self._on_dsp_completed(result)
            self.statusBar().showMessage(f"Successfully loaded and analyzed WAV: {filename}")
            
        except Exception as e:
            QMessageBox.critical(self, "WAV Loading Failed", f"Could not load selected WAV file:\n{str(e)}")


# Fallback helper to query sessions without deep DB bindings in MainWindow
def get_all_sessions_fallback(db_path: str) -> list[dict]:
    import sqlite3
    if not os.path.exists(db_path):
        return []
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT s.session_id, COUNT(p.id) as packet_count FROM sessions s LEFT JOIN packets p ON s.session_id = p.session_id GROUP BY s.session_id")
        rows = cursor.fetchall()
        sessions = [dict(row) for row in rows]
        conn.close()
        return sessions
    except Exception:
        return []
