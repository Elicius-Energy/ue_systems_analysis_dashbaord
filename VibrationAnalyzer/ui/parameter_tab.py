from PySide6.QtWidgets import QWidget, QVBoxLayout, QGridLayout, QGroupBox, QLabel, QHBoxLayout
from PySide6.QtCore import Slot
from ..export import time_str_from_seconds

class ParameterTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # Container for horizontal split
        h_layout = QHBoxLayout()
        h_layout.setSpacing(15)

        # 1. Left Group - Header Parameters
        grp_header = QGroupBox("Header Parameters (ESP32 / STM32)", self)
        grid_head = QGridLayout(grp_header)
        grid_head.setSpacing(10)
        
        self.header_fields = [
            ("Device ID", "device_id", ""),
            ("Firmware Version", "fw_version", ""),
            ("Acquisition Number", "acquisition_num", ""),
            ("Timestamp", "timestamp_str", ""),
            ("Sample Rate", "sample_rate_hz", "Hz"),
            ("Number of Samples", "num_samples", ""),
            ("ADC Resolution", "adc_resolution", "bits"),
            ("Sensor Gain", "sensor_gain", "X"),
            ("Board Temperature", "board_temp_c", "°C"),
            ("Acquisition Mode", "acq_mode", ""),
            ("Signal Health", "signal_health", "/ 100")
        ]
        
        self.lbls_head = {}
        for idx, (label_text, key, unit) in enumerate(self.header_fields):
            lbl_name = QLabel(f"<b>{label_text}:</b>", grp_header)
            lbl_val = QLabel("--", grp_header)
            lbl_val.setStyleSheet("color: #00ffcc; font-weight: bold;")
            
            grid_head.addWidget(lbl_name, idx, 0)
            grid_head.addWidget(lbl_val, idx, 1)
            grid_head.addWidget(QLabel(unit, grp_header), idx, 2)
            
            self.lbls_head[key] = lbl_val
            
        grid_head.setColumnStretch(1, 1)
        h_layout.addWidget(grp_header, stretch=1)

        # 2. Right Group - Signal Statistics
        grp_signal = QGroupBox("Signal Statistics & DSP Parameters", self)
        grid_sig = QGridLayout(grp_signal)
        grid_sig.setSpacing(10)
        
        self.signal_fields = [
            ("RMS Amplitude", "rms", "g"),
            ("Peak Value", "peak", "g"),
            ("Peak-to-Peak", "peak_to_peak", "g"),
            ("Crest Factor", "crest_factor", ""),
            ("Kurtosis", "kurtosis", ""),
            ("Skewness", "skewness", ""),
            ("Entropy", "entropy", "bits"),
            ("Noise Floor", "noise_floor", "g"),
            ("SNR (Signal-to-Noise)", "snr", "dB"),
            ("THD (Harmonic Distortion)", "thd_pct", "%"),
            ("Total Spectral Energy", "total_energy", "")
        ]
        
        self.lbls_sig = {}
        for idx, (label_text, key, unit) in enumerate(self.signal_fields):
            lbl_name = QLabel(f"<b>{label_text}:</b>", grp_signal)
            lbl_val = QLabel("--", grp_signal)
            lbl_val.setStyleSheet("color: #0055ff; font-weight: bold;")
            
            grid_sig.addWidget(lbl_name, idx, 0)
            grid_sig.addWidget(lbl_val, idx, 1)
            grid_sig.addWidget(QLabel(unit, grp_signal), idx, 2)
            
            self.lbls_sig[key] = lbl_val
            
        grid_sig.setColumnStretch(1, 1)
        h_layout.addWidget(grp_signal, stretch=1)

        layout.addLayout(h_layout)
        layout.addStretch()

    @Slot(dict, dict)
    def update_parameters(self, header: dict, stats: dict):
        """
        Updates values in both panels from incoming packet header and calculated statistics.
        """
        # Header update
        for key, lbl in self.lbls_head.items():
            if key == "timestamp_str":
                lbl.setText(time_str_from_seconds(header["timestamp"]))
            elif key in header:
                val = header[key]
                if isinstance(val, float):
                    lbl.setText(f"{val:.1f}")
                else:
                    lbl.setText(str(val))

        # Statistics update
        for key, lbl in self.lbls_sig.items():
            if key == "thd_pct":
                # Convert THD decimal ratio to percentage
                lbl.setText(f"{stats.get('thd', 0) * 100:.2f}")
            elif key in stats:
                val = stats[key]
                if key in ["crest_factor", "kurtosis", "skewness", "entropy", "snr"]:
                    lbl.setText(f"{val:.2f}")
                elif key == "total_energy":
                    lbl.setText(f"{val:.3e}")
                else:
                    lbl.setText(f"{val:.6f}")
                    
        # Update colors on signal health warnings
        health = header.get("signal_health", 100)
        health_label = self.lbls_head["signal_health"]
        if health > 80:
            health_label.setStyleSheet("color: #00ffcc; font-weight: bold;")  # Green/Cyan
        elif health > 50:
            health_label.setStyleSheet("color: #ffaa00; font-weight: bold;")  # Orange Warning
        else:
            health_label.setStyleSheet("color: #ff3333; font-weight: bold;")  # Red Critical
