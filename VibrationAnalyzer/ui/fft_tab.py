import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QCheckBox, QPushButton, QComboBox, QLabel
from PySide6.QtCore import Slot, Signal, Qt
from PySide6.QtGui import QColor
import pyqtgraph as pg
from ..config import PLOT_BACKGROUND, PLOT_GRID_COLOR, PLOT_TRACE_COLOR, dB_REFERENCE_ACCEL, dB_REFERENCE_VEL

class FftTab(QWidget):
    # Signals to communicate cursor drag coordinates back to bottom panel
    # Emits: (cursor_id, x_val, y_val, x_unit, y_unit)
    sig_cursor_moved = Signal(str, float, float, str, str)
    sig_delta_updated = Signal(float, float, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.freqs = np.array([])
        self.mags_g = np.array([])  # magnitudes stored in g
        
        # Display settings
        self.y_unit = "dB"
        self.x_scale = "linear"  # linear or log
        
        # Cursors
        self.cursor_a_line = None
        self.cursor_b_line = None
        self.lock_delta = False
        self.locked_diff = None
        
        # Harmonic markers
        self.harmonic_lines = []
        self.harmonic_enabled = False
        self.harmonic_fund = 10.0
        self.harmonic_color = QColor("#ffaa00")
        
        # Bearing overlay lines
        self.bearing_lines = {}
        self.bearing_data = None
        
        # Overlay traces (saved runs)
        self.overlays = {}  # {name: {"freqs": f, "mags_g": m, "plot_item": item, "visible": bool, "color": color}}
        self.overlay_colors = ["#ff00ff", "#ffff00", "#00ff00", "#ff0000"]
        
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Top Plot Control Box
        h_ctrl = QHBoxLayout()
        h_ctrl.addWidget(QLabel("Y Axis:"))
        self.cmb_y_unit = QComboBox(self)
        self.cmb_y_unit.addItems(["g", "m/s²", "mm/s", "dB"])
        self.cmb_y_unit.setCurrentText("dB")
        self.cmb_y_unit.currentTextChanged.connect(self.set_y_unit)
        h_ctrl.addWidget(self.cmb_y_unit)
        
        self.chk_log_x = QCheckBox("Log Freq Scale", self)
        self.chk_log_x.toggled.connect(self.set_x_scale_log)
        h_ctrl.addWidget(self.chk_log_x)
        
        h_ctrl.addStretch()
        
        # Overlay controls
        self.btn_save_overlay = QPushButton("Save Overlay", self)
        self.btn_save_overlay.clicked.connect(self.save_current_to_overlay)
        h_ctrl.addWidget(self.btn_save_overlay)
        
        self.btn_clear_overlays = QPushButton("Clear Overlays", self)
        self.btn_clear_overlays.clicked.connect(self.clear_all_overlays)
        h_ctrl.addWidget(self.btn_clear_overlays)
        
        layout.addLayout(h_ctrl)

        # Plot Widget
        self.plot_widget = pg.PlotWidget(self)
        self.plot_widget.setBackground(PLOT_BACKGROUND)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.3)
        
        # Style grid lines
        grid_pen = pg.mkPen(PLOT_GRID_COLOR, width=1)
        self.plot_widget.getPlotItem().getAxis('bottom').setPen(grid_pen)
        self.plot_widget.getPlotItem().getAxis('left').setPen(grid_pen)
        
        # Axis Labels
        self.plot_widget.setLabel('bottom', "Frequency", units='Hz', color='#cbd5e1')
        self.plot_widget.setLabel('left', "Amplitude", units='dB', color='#cbd5e1')
        
        # Main trace
        self.trace_pen = pg.mkPen(PLOT_TRACE_COLOR, width=1.5)
        self.main_trace = self.plot_widget.plot(name="Live FFT", pen=self.trace_pen)
        
        layout.addWidget(self.plot_widget)

        # Connect plot signal for crosshair / coordinate tracker
        self.crosshair_vertical = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#334155", style=Qt.PenStyle.DotLine))
        self.crosshair_horizontal = pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen("#334155", style=Qt.PenStyle.DotLine))
        self.plot_widget.addItem(self.crosshair_vertical)
        self.plot_widget.addItem(self.crosshair_horizontal)
        
        self.plot_widget.scene().sigMouseMoved.connect(self._on_mouse_moved)

    @Slot(np.ndarray, np.ndarray)
    def update_fft(self, freqs: np.ndarray, magnitudes_g: np.ndarray):
        """
        Processes and displays the single-sided FFT spectrum.
        """
        self.freqs = freqs
        self.mags_g = magnitudes_g
        self.replot()

    def convert_magnitudes(self, freqs: np.ndarray, mags_g: np.ndarray, target_unit: str) -> np.ndarray:
        if target_unit == "g":
            return mags_g
            
        elif target_unit == "m/s²":
            return mags_g * 9.80665
            
        elif target_unit == "mm/s":
            # Integrate: v = (a_g * 9806.65) / (2 * pi * f)
            vel = np.zeros_like(mags_g)
            mask = freqs > 0.05
            vel[mask] = (mags_g[mask] * 9806.65) / (2.0 * np.pi * freqs[mask])
            return vel
            
        elif target_unit == "dB":
            # 20 * log10(magnitude / 1e-6 g)
            with np.errstate(divide='ignore'):
                db = 20 * np.log10(mags_g / dB_REFERENCE_ACCEL)
            db[np.isinf(db) | np.isnan(db)] = -100.0  # floor limit
            return db
            
        return mags_g

    def replot(self):
        if len(self.freqs) == 0:
            return
            
        y_vals = self.convert_magnitudes(self.freqs, self.mags_g, self.y_unit)
        self.main_trace.setData(self.freqs, y_vals)
        
        # Redraw overlays
        for name, data in self.overlays.items():
            if data["visible"]:
                oy_vals = self.convert_magnitudes(data["freqs"], data["mags_g"], self.y_unit)
                data["plot_item"].setData(data["freqs"], oy_vals)

        # Force cursor constraints / update cursor label heights
        self._update_cursor_positions()

    @Slot(str)
    def set_y_unit(self, unit: str):
        self.y_unit = unit
        label_map = {
            "g": ("Acceleration", "g"),
            "m/s²": ("Acceleration", "m/s²"),
            "mm/s": ("Velocity", "mm/s"),
            "dB": ("Amplitude", "dB")
        }
        name, units = label_map.get(unit, ("Acceleration", "g"))
        self.plot_widget.setLabel('left', name, units=units, color='#cbd5e1')
        self.replot()

    @Slot(bool)
    def set_x_scale_log(self, log_enable: bool):
        self.x_scale = "log" if log_enable else "linear"
        self.plot_widget.getPlotItem().setLogMode(x=log_enable, y=False)

    # --- Cursors ---
    @Slot(bool)
    def toggle_cursor_a(self, enabled: bool):
        if enabled:
            if not self.cursor_a_line:
                # Place initially in center
                init_x = np.median(self.freqs) if len(self.freqs) > 0 else 100.0
                self.cursor_a_line = pg.InfiniteLine(pos=init_x, angle=90, movable=True,
                                                    pen=pg.mkPen("#ff0033", width=2, style=Qt.PenStyle.SolidLine))
                self.plot_widget.addItem(self.cursor_a_line)
                self.cursor_a_line.sigPositionChanged.connect(self._on_cursor_a_moved)
            self.cursor_a_line.show()
            self._on_cursor_a_moved(self.cursor_a_line)
        else:
            if self.cursor_a_line:
                self.cursor_a_line.hide()
            self._update_deltas()

    @Slot(bool)
    def toggle_cursor_b(self, enabled: bool):
        if enabled:
            if not self.cursor_b_line:
                init_x = (np.median(self.freqs) * 1.2) if len(self.freqs) > 0 else 150.0
                self.cursor_b_line = pg.InfiniteLine(pos=init_x, angle=90, movable=True,
                                                    pen=pg.mkPen("#33ccff", width=2, style=Qt.PenStyle.SolidLine))
                self.plot_widget.addItem(self.cursor_b_line)
                self.cursor_b_line.sigPositionChanged.connect(self._on_cursor_b_moved)
            self.cursor_b_line.show()
            self._on_cursor_b_moved(self.cursor_b_line)
        else:
            if self.cursor_b_line:
                self.cursor_b_line.hide()
            self._update_deltas()

    @Slot(bool)
    def toggle_lock_delta(self, locked: bool):
        self.lock_delta = locked
        if locked and self.cursor_a_line and self.cursor_b_line:
            self.locked_diff = self.cursor_b_line.getXPos() - self.cursor_a_line.getXPos()

    def _on_cursor_a_moved(self, line):
        x = line.getXPos()
        y = self._get_amplitude_at_freq(x)
        self.sig_cursor_moved.emit("A", x, y, "Hz", self.y_unit)
        
        if self.lock_delta and self.cursor_b_line and self.locked_diff is not None:
            # Block B's change signal temporarily to prevent recursive loops
            self.cursor_b_line.sigPositionChanged.disconnect(self._on_cursor_b_moved)
            self.cursor_b_line.setXPos(x + self.locked_diff)
            self.cursor_b_line.sigPositionChanged.connect(self._on_cursor_b_moved)
            # Notify B updated
            xb = self.cursor_b_line.getXPos()
            yb = self._get_amplitude_at_freq(xb)
            self.sig_cursor_moved.emit("B", xb, yb, "Hz", self.y_unit)

        self._update_deltas()

    def _on_cursor_b_moved(self, line):
        x = line.getXPos()
        y = self._get_amplitude_at_freq(x)
        self.sig_cursor_moved.emit("B", x, y, "Hz", self.y_unit)
        
        if self.lock_delta and self.cursor_a_line and self.locked_diff is not None:
            self.cursor_a_line.sigPositionChanged.disconnect(self._on_cursor_a_moved)
            self.cursor_a_line.setXPos(x - self.locked_diff)
            self.cursor_a_line.sigPositionChanged.connect(self._on_cursor_a_moved)
            xa = self.cursor_a_line.getXPos()
            ya = self._get_amplitude_at_freq(xa)
            self.sig_cursor_moved.emit("A", xa, ya, "Hz", self.y_unit)
            
        elif self.cursor_a_line:
            self.locked_diff = x - self.cursor_a_line.getXPos()

        self._update_deltas()

    def _update_cursor_positions(self):
        if self.cursor_a_line and self.cursor_a_line.isVisible():
            self._on_cursor_a_moved(self.cursor_a_line)
        if self.cursor_b_line and self.cursor_b_line.isVisible():
            self._on_cursor_b_moved(self.cursor_b_line)

    def _update_deltas(self):
        if (self.cursor_a_line and self.cursor_a_line.isVisible() and
            self.cursor_b_line and self.cursor_b_line.isVisible()):
            
            xa = self.cursor_a_line.getXPos()
            xb = self.cursor_b_line.getXPos()
            ya = self._get_amplitude_at_freq(xa)
            yb = self._get_amplitude_at_freq(xb)
            
            dx = abs(xb - xa)
            dy = abs(yb - ya)
            self.sig_delta_updated.emit(dx, dy, "Hz", self.y_unit)

    def _get_amplitude_at_freq(self, target_f: float) -> float:
        if len(self.freqs) == 0:
            return 0.0
        # Find nearest index
        idx = np.argmin(np.abs(self.freqs - target_f))
        y_vals = self.convert_magnitudes(self.freqs, self.mags_g, self.y_unit)
        return y_vals[idx]

    # --- Harmonic Markers ---
    @Slot(bool)
    def toggle_harmonics(self, enabled: bool):
        self.harmonic_enabled = enabled
        self._draw_harmonics()

    @Slot(float)
    def set_harmonic_fundamental(self, freq: float):
        self.harmonic_fund = freq
        if self.harmonic_enabled:
            self._draw_harmonics()

    @Slot(QColor)
    def set_harmonic_color(self, color: QColor):
        self.harmonic_color = color
        if self.harmonic_enabled:
            self._draw_harmonics()

    def _draw_harmonics(self):
        # Remove old lines
        for line in self.harmonic_lines:
            self.plot_widget.removeItem(line)
        self.harmonic_lines.clear()
        
        if not self.harmonic_enabled or self.harmonic_fund <= 0:
            return
            
        max_f = self.freqs[-1] if len(self.freqs) > 0 else 5000.0
        pen = pg.mkPen(self.harmonic_color.name(), width=1.0, style=Qt.PenStyle.DashLine)
        
        for h in range(1, 101):  # 1X to 100X
            freq = self.harmonic_fund * h
            if freq > max_f:
                break
            inf_line = pg.InfiniteLine(pos=freq, angle=90, movable=False, pen=pen,
                                      label=f"{h}X", labelOpts={'position': 0.85, 'color': '#cbd5e1'})
            self.plot_widget.addItem(inf_line)
            self.harmonic_lines.append(inf_line)

    # --- Bearing Fault Overlays ---
    @Slot(dict)
    def update_bearing_frequencies(self, bearing_data: dict):
        self.bearing_data = bearing_data
        # Update lines that are already visible
        self._draw_bearing_overlays()

    @Slot(str, bool)
    def toggle_bearing_overlay(self, key_name: str, visible: bool):
        if not hasattr(self, 'bearing_visibility'):
            self.bearing_visibility = {}
        self.bearing_visibility[key_name] = visible
        self._draw_bearing_overlays()

    def _draw_bearing_overlays(self):
        # Clear existing bearing lines
        for key, lines in self.bearing_lines.items():
            for line in lines:
                self.plot_widget.removeItem(line)
        self.bearing_lines.clear()

        if not self.bearing_data:
            return

        vis_map = getattr(self, 'bearing_visibility', {})
        
        # Unique color keys for each defect overlay
        color_map = {
            "shaft": "#ffffff",
            "BPFO": "#ff33ff",
            "BPFI": "#33ff55",
            "BSF": "#ffff33",
            "FTF": "#ff9933"
        }
        
        harmonics = self.bearing_data.get("harmonics", {})
        
        for key, freqs in harmonics.items():
            if not vis_map.get(key, False):
                continue
                
            color = color_map.get(key, "#ffffff")
            pen = pg.mkPen(color, width=1.2, style=Qt.PenStyle.DotLine)
            self.bearing_lines[key] = []
            
            # Draw up to 5 harmonics for bearing frequencies
            max_h = 5 if key != "shaft" else 10
            for idx, f in enumerate(freqs[:max_h]):
                inf_line = pg.InfiniteLine(pos=f, angle=90, movable=False, pen=pen,
                                          label=f"{key} {idx+1}X" if idx > 0 else f"{key}",
                                          labelOpts={'position': 0.90, 'color': color})
                self.plot_widget.addItem(inf_line)
                self.bearing_lines[key].append(inf_line)

    # --- FFT Overlays (Compare runs) ---
    @Slot()
    def save_current_to_overlay(self):
        if len(self.freqs) == 0:
            return
            
        slot_idx = len(self.overlays)
        if slot_idx >= 4:
            # Overwrite first one (round robin or clear list)
            first_key = list(self.overlays.keys())[0]
            self.plot_widget.removeItem(self.overlays[first_key]["plot_item"])
            del self.overlays[first_key]
            slot_idx = len(self.overlays)
            
        name = f"Overlay {slot_idx + 1}"
        color = self.overlay_colors[slot_idx]
        
        pen = pg.mkPen(color, width=1.0)
        p_item = self.plot_widget.plot(pen=pen, name=name)
        
        self.overlays[name] = {
            "freqs": np.copy(self.freqs),
            "mags_g": np.copy(self.mags_g),
            "plot_item": p_item,
            "visible": True,
            "color": color
        }
        self.replot()

    @Slot()
    def clear_all_overlays(self):
        for name, data in self.overlays.items():
            self.plot_widget.removeItem(data["plot_item"])
        self.overlays.clear()

    # --- Mouse Tracking Crosshair ---
    def _on_mouse_moved(self, evt):
        pos = evt
        if self.plot_widget.sceneBoundingRect().contains(pos):
            mouse_point = self.plot_widget.getPlotItem().vb.mapSceneToView(pos)
            x = mouse_point.x()
            y = mouse_point.y()
            
            # Snap crosshair
            self.crosshair_vertical.setPos(x)
            self.crosshair_horizontal.setPos(y)
