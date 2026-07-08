import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel
from PySide6.QtCore import Slot
import pyqtgraph as pg
from ..config import PLOT_BACKGROUND, PLOT_GRID_COLOR, PLOT_TRACE_COLOR

class WaveformTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.samples = np.array([])
        self.fs = 1000.0
        self.scale_g = 1e-6
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # 1. Left Plot Panel
        v_plot_lay = QVBoxLayout()
        self.plot_widget = pg.PlotWidget(self)
        self.plot_widget.setBackground(PLOT_BACKGROUND)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        
        # Pen colors
        grid_pen = pg.mkPen(PLOT_GRID_COLOR, width=1)
        self.plot_widget.getPlotItem().getAxis('bottom').setPen(grid_pen)
        self.plot_widget.getPlotItem().getAxis('left').setPen(grid_pen)
        
        self.plot_widget.setLabel('bottom', "Time", units='s', color='#cbd5e1')
        self.plot_widget.setLabel('left', "Acceleration", units='g', color='#cbd5e1')
        
        self.trace_pen = pg.mkPen(PLOT_TRACE_COLOR, width=1.0)
        self.wave_trace = self.plot_widget.plot(pen=self.trace_pen)
        
        # Add peak markers scatter plot
        self.peak_scatter = pg.ScatterPlotItem(size=8, pen=pg.mkPen('r', width=1), brush=pg.mkBrush('r'))
        self.plot_widget.addItem(self.peak_scatter)
        
        v_plot_lay.addWidget(self.plot_widget)
        layout.addLayout(v_plot_lay, stretch=7)

        # 2. Right Stats Panel
        grp_stats = QGroupBox("Signal Statistics", self)
        grid_stats = QGridLayout(grp_stats)
        
        self.stat_labels = {}
        metrics = [
            ("RMS", "rms", "g"),
            ("Peak", "peak", "g"),
            ("Peak-to-Peak", "peak_to_peak", "g"),
            ("Crest Factor", "crest_factor", ""),
            ("Mean (DC Offset)", "mean", "g"),
            ("Std Dev", "std_dev", "g"),
            ("Variance", "variance", "g²"),
            ("Kurtosis", "kurtosis", ""),
            ("Skewness", "skewness", ""),
            ("Entropy", "entropy", "bits")
        ]
        
        for idx, (label_text, key, unit) in enumerate(metrics):
            lbl_name = QLabel(f"<b>{label_text}:</b>", grp_stats)
            lbl_val = QLabel("--", grp_stats)
            lbl_val.setStyleSheet("color: #00ffcc; font-weight: bold;")
            
            grid_stats.addWidget(lbl_name, idx, 0)
            grid_stats.addWidget(lbl_val, idx, 1)
            grid_stats.addWidget(QLabel(unit, grp_stats), idx, 2)
            
            self.stat_labels[key] = lbl_val
            
        grid_stats.setColumnStretch(1, 1)
        
        # Add layout wrapper to hold stats on top
        v_stats_wrapper = QVBoxLayout()
        v_stats_wrapper.addWidget(grp_stats)
        v_stats_wrapper.addStretch()
        
        layout.addLayout(v_stats_wrapper, stretch=3)

    @Slot(np.ndarray, float, float)
    def update_waveform(self, samples: np.ndarray, sample_rate_hz: float, scale_g: float = 1e-6):
        """
        Updates the time-series plot and statistical dashboard.
        """
        self.samples = samples
        self.fs = sample_rate_hz
        self.scale_g = scale_g
        
        if len(samples) == 0:
            return
            
        # Convert to g
        g_samples = samples * scale_g
        time_axis = np.arange(len(samples)) / sample_rate_hz
        
        self.wave_trace.setData(time_axis, g_samples)
        
        # Run local peak detection (peaks > 2 * RMS)
        mean_val = np.mean(g_samples)
        ac_samples = g_samples - mean_val
        rms_val = np.sqrt(np.mean(ac_samples**2))
        
        # Detect peaks (local absolute maxima higher than 2.0x RMS)
        peak_indices = []
        threshold = 2.0 * rms_val
        for i in range(1, len(ac_samples) - 1):
            if abs(ac_samples[i]) > threshold:
                if abs(ac_samples[i]) >= abs(ac_samples[i-1]) and abs(ac_samples[i]) >= abs(ac_samples[i+1]):
                    peak_indices.append(i)
                    
        # Limit markers to top 15 peaks to avoid visual clutter
        if peak_indices:
            peak_indices.sort(key=lambda idx: abs(ac_samples[idx]), reverse=True)
            top_peaks = peak_indices[:15]
            self.peak_scatter.setData(time_axis[top_peaks], g_samples[top_peaks])
        else:
            self.peak_scatter.clear()

    @Slot(dict)
    def update_statistics(self, stats: dict):
        """
        Updates the text fields on the statistics grid.
        """
        for key, lbl in self.stat_labels.items():
            if key in stats:
                val = stats[key]
                if key in ["crest_factor", "kurtosis", "skewness", "entropy"]:
                    lbl.setText(f"{val:.2f}")
                elif key == "variance":
                    lbl.setText(f"{val:.3e}")
                else:
                    lbl.setText(f"{val:.6f}")
