import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QSplitter
from PySide6.QtCore import Slot, Signal, Qt
import pyqtgraph as pg
from ..config import PLOT_BACKGROUND, PLOT_GRID_COLOR, PLOT_TRACE_COLOR, dB_REFERENCE_ACCEL

class DualTab(QWidget):
    # Signals to update bottom cursor bar
    sig_cursor_moved = Signal(str, float, float, str, str)
    sig_delta_updated = Signal(float, float, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.freqs = np.array([])
        self.mags_g = np.array([])
        self.samples = np.array([])
        self.fs = 1000.0
        self.scale_g = 1e-6
        
        self.cursor_a_time = None
        self.cursor_b_time = None
        self.cursor_a_freq = None
        self.cursor_b_freq = None
        
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # Use QSplitter to allow resizing the upper/lower plots
        splitter = QSplitter(Qt.Orientation.Vertical, self)
        
        # 1. Upper Plot - Time Series Waveform
        self.plot_time = pg.PlotWidget(self)
        self.plot_time.setBackground(PLOT_BACKGROUND)
        self.plot_time.showGrid(x=True, y=True, alpha=0.3)
        self.plot_time.setLabel('bottom', "Time", units='s', color='#cbd5e1')
        self.plot_time.setLabel('left', "Acceleration", units='g', color='#cbd5e1')
        self.trace_time = self.plot_time.plot(pen=pg.mkPen(PLOT_TRACE_COLOR, width=1.0))
        splitter.addWidget(self.plot_time)

        # 2. Lower Plot - FFT Spectrum
        self.plot_fft = pg.PlotWidget(self)
        self.plot_fft.setBackground(PLOT_BACKGROUND)
        self.plot_fft.showGrid(x=True, y=True, alpha=0.3)
        self.plot_fft.setLabel('bottom', "Frequency", units='Hz', color='#cbd5e1')
        self.plot_fft.setLabel('left', "Amplitude", units='dB', color='#cbd5e1')
        self.trace_fft = self.plot_fft.plot(pen=pg.mkPen(PLOT_TRACE_COLOR, width=1.2))
        splitter.addWidget(self.plot_fft)
        
        # Set grid borders
        grid_pen = pg.mkPen(PLOT_GRID_COLOR, width=1)
        for p in [self.plot_time, self.plot_fft]:
            p.getPlotItem().getAxis('bottom').setPen(grid_pen)
            p.getPlotItem().getAxis('left').setPen(grid_pen)

        layout.addWidget(splitter)

    @Slot(np.ndarray, np.ndarray, np.ndarray, float, float)
    def update_dual_views(self, samples: np.ndarray, freqs: np.ndarray, magnitudes_g: np.ndarray, 
                          sample_rate_hz: float, scale_g: float = 1e-6):
        """
        Updates the plots for both views simultaneously.
        """
        self.samples = samples
        self.freqs = freqs
        self.mags_g = magnitudes_g
        self.fs = sample_rate_hz
        self.scale_g = scale_g
        
        if len(samples) > 0:
            time_axis = np.arange(len(samples)) / sample_rate_hz
            self.trace_time.setData(time_axis, samples * scale_g)
            
        if len(freqs) > 0:
            with np.errstate(divide='ignore'):
                mags_db = 20 * np.log10(magnitudes_g / dB_REFERENCE_ACCEL)
            mags_db[np.isinf(mags_db) | np.isnan(mags_db)] = -100.0
            self.trace_fft.setData(freqs, mags_db)
            
        self._update_cursors()

    @Slot(bool)
    def toggle_cursor_a(self, enabled: bool):
        if enabled:
            if not self.cursor_a_time:
                # Add cursor line to Time plot
                init_t = len(self.samples) / (2.0 * self.fs) if self.samples.size > 0 else 0.5
                self.cursor_a_time = pg.InfiniteLine(pos=init_t, angle=90, movable=True,
                                                     pen=pg.mkPen("#ff0033", width=1.5))
                self.plot_time.addItem(self.cursor_a_time)
                self.cursor_a_time.sigPositionChanged.connect(self._on_time_cursor_a_moved)
                
            if not self.cursor_a_freq:
                # Add cursor line to FFT plot
                init_f = np.median(self.freqs) if self.freqs.size > 0 else 100.0
                self.cursor_a_freq = pg.InfiniteLine(pos=init_f, angle=90, movable=True,
                                                     pen=pg.mkPen("#ff0033", width=1.5))
                self.plot_fft.addItem(self.cursor_a_freq)
                self.cursor_a_freq.sigPositionChanged.connect(self._on_freq_cursor_a_moved)
                
            self.cursor_a_time.show()
            self.cursor_a_freq.show()
        else:
            if self.cursor_a_time:
                self.cursor_a_time.hide()
            if self.cursor_a_freq:
                self.cursor_a_freq.hide()

    @Slot(bool)
    def toggle_cursor_b(self, enabled: bool):
        if enabled:
            if not self.cursor_b_time:
                init_t = len(self.samples) / (1.5 * self.fs) if self.samples.size > 0 else 0.7
                self.cursor_b_time = pg.InfiniteLine(pos=init_t, angle=90, movable=True,
                                                     pen=pg.mkPen("#33ccff", width=1.5))
                self.plot_time.addItem(self.cursor_b_time)
                self.cursor_b_time.sigPositionChanged.connect(self._on_time_cursor_b_moved)
                
            if not self.cursor_b_freq:
                init_f = (np.median(self.freqs) * 1.2) if self.freqs.size > 0 else 200.0
                self.cursor_b_freq = pg.InfiniteLine(pos=init_f, angle=90, movable=True,
                                                     pen=pg.mkPen("#33ccff", width=1.5))
                self.plot_fft.addItem(self.cursor_b_freq)
                self.cursor_b_freq.sigPositionChanged.connect(self._on_freq_cursor_b_moved)
                
            self.cursor_b_time.show()
            self.cursor_b_freq.show()
        else:
            if self.cursor_b_time:
                self.cursor_b_time.hide()
            if self.cursor_b_freq:
                self.cursor_b_freq.hide()

    def _on_time_cursor_a_moved(self, line):
        x = line.getXPos()
        y = self._get_wave_val_at_time(x)
        self.sig_cursor_moved.emit("A", x, y, "s", "g")

    def _on_time_cursor_b_moved(self, line):
        x = line.getXPos()
        y = self._get_wave_val_at_time(x)
        self.sig_cursor_moved.emit("B", x, y, "s", "g")

    def _on_freq_cursor_a_moved(self, line):
        x = line.getXPos()
        y = self._get_fft_val_at_freq(x)
        self.sig_cursor_moved.emit("A", x, y, "Hz", "g")

    def _on_freq_cursor_b_moved(self, line):
        x = line.getXPos()
        y = self._get_fft_val_at_freq(x)
        self.sig_cursor_moved.emit("B", x, y, "Hz", "g")

    def _update_cursors(self):
        if self.cursor_a_time and self.cursor_a_time.isVisible():
            self._on_time_cursor_a_moved(self.cursor_a_time)
        if self.cursor_b_time and self.cursor_b_time.isVisible():
            self._on_time_cursor_b_moved(self.cursor_b_time)
        if self.cursor_a_freq and self.cursor_a_freq.isVisible():
            self._on_freq_cursor_a_moved(self.cursor_a_freq)
        if self.cursor_b_freq and self.cursor_b_freq.isVisible():
            self._on_freq_cursor_b_moved(self.cursor_b_freq)

    def _get_wave_val_at_time(self, target_t: float) -> float:
        if self.samples.size == 0:
            return 0.0
        time_axis = np.arange(len(self.samples)) / self.fs
        idx = np.argmin(np.abs(time_axis - target_t))
        return self.samples[idx] * self.scale_g

    def _get_fft_val_at_freq(self, target_f: float) -> float:
        if self.freqs.size == 0:
            return 0.0
        idx = np.argmin(np.abs(self.freqs - target_f))
        return self.mags_g[idx]
