import numpy as np
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton, QFileDialog
from PySide6.QtCore import Slot
import pyqtgraph as pg
from ..config import PLOT_BACKGROUND

# Fallback color stops used when a named colormap is not found
_COLORMAPS = {
    "inferno": [
        (0.0,   (0,   0,   0,   255)),
        (0.25,  (90,  0,   110, 255)),
        (0.5,   (200, 50,  0,   255)),
        (0.75,  (255, 165, 0,   255)),
        (1.0,   (255, 255, 200, 255)),
    ],
    "viridis": [
        (0.0,   (68,  1,   84,  255)),
        (0.25,  (59,  82,  139, 255)),
        (0.5,   (33,  145, 140, 255)),
        (0.75,  (94,  201, 97,  255)),
        (1.0,   (253, 231, 37,  255)),
    ],
    "thermal": [
        (0.0,   (0,   0,   80,  255)),
        (0.33,  (0,   80,  200, 255)),
        (0.66,  (200, 100, 0,   255)),
        (1.0,   (255, 255, 255, 255)),
    ],
    "halo": [
        (0.0,   (0,   0,   0,   255)),
        (0.3,   (0,   50,  120, 255)),
        (0.7,   (0,   180, 255, 255)),
        (1.0,   (255, 255, 255, 255)),
    ],
}

def _make_colormap(name: str) -> pg.ColorMap:
    """Builds a pg.ColorMap from a named preset or falls back to inferno."""
    # Try pyqtgraph built-in first
    try:
        return pg.colormap.get(name, source="matplotlib")
    except Exception:
        pass
    try:
        return pg.colormap.get(name)
    except Exception:
        pass
    # Manual fallback
    stops_data = _COLORMAPS.get(name, _COLORMAPS["inferno"])
    stops = [s[0] for s in stops_data]
    colors = [s[1] for s in stops_data]
    return pg.ColorMap(stops, colors)


class WaterfallTab(QWidget):
    def __init__(self, parent=None, history_len: int = 100):
        super().__init__(parent)
        self.history_len = history_len
        self.freqs = np.array([])
        self.buffer = None          # Shape: (history_len, num_bins)
        self.row_counter = 0
        self.current_colormap_name = "inferno"
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # ── Control bar ──────────────────────────────────────────────────
        h_ctrl = QHBoxLayout()
        h_ctrl.addWidget(QLabel("Color Map:"))

        self.cmb_colormap = QComboBox(self)
        self.cmb_colormap.addItems(list(_COLORMAPS.keys()))
        self.cmb_colormap.currentTextChanged.connect(self._on_colormap_changed)
        h_ctrl.addWidget(self.cmb_colormap)

        self.btn_reset = QPushButton("Reset History", self)
        self.btn_reset.clicked.connect(self.reset_history)
        h_ctrl.addWidget(self.btn_reset)

        self.btn_export = QPushButton("Export Screenshot", self)
        self.btn_export.clicked.connect(self.export_image)
        h_ctrl.addWidget(self.btn_export)

        h_ctrl.addStretch()
        layout.addLayout(h_ctrl)

        # ── GraphicsLayoutWidget (plot + histogram side-by-side) ─────────
        self.glw = pg.GraphicsLayoutWidget()
        self.glw.setBackground(PLOT_BACKGROUND)
        layout.addWidget(self.glw)

        # Main plot
        self.plot_item = self.glw.addPlot(row=0, col=0)
        self.plot_item.setLabel("bottom", "Frequency", units="Hz", color="#cbd5e1")
        self.plot_item.setLabel("left",   "Acquisition History",   color="#cbd5e1")

        # Image item (the heatmap)
        self.image_item = pg.ImageItem()
        self.plot_item.addItem(self.image_item)

        # Histogram / colour-bar in the next column
        self.hist_lut = pg.HistogramLUTItem(image=self.image_item)
        self.glw.addItem(self.hist_lut, row=0, col=1)
        self.hist_lut.setFixedWidth(90)

        # Apply the default colormap
        self._apply_colormap("inferno")

    # ── Colormap helpers ─────────────────────────────────────────────────

    def _apply_colormap(self, name: str):
        """Set the colormap on the HistogramLUTItem using the gradient editor."""
        cmap = _make_colormap(name)
        # In pyqtgraph ≥ 0.13 we set the gradient via the LUT item's gradient attribute
        lut = cmap.getLookupTable(nPts=256, alpha=False)
        self.image_item.setLookupTable(lut)
        self.current_colormap_name = name

    @Slot(str)
    def _on_colormap_changed(self, name: str):
        self._apply_colormap(name)

    # ── Data ingestion ───────────────────────────────────────────────────

    @Slot(np.ndarray, np.ndarray)
    def add_spectrum(self, freqs: np.ndarray, magnitudes: np.ndarray):
        """Append a new FFT sweep row to the scrolling waterfall buffer."""
        if len(freqs) == 0 or len(magnitudes) == 0:
            return

        self.freqs = freqs
        num_bins = len(magnitudes)

        if self.buffer is None or self.buffer.shape[1] != num_bins:
            self.buffer = np.zeros((self.history_len, num_bins), dtype=np.float32)
            self.row_counter = 0

            # Set the image axis transform so X maps to frequency
            dx = freqs[-1] / num_bins if num_bins > 0 else 1.0
            tr = pg.QtGui.QTransform()
            tr.scale(dx, 1.0)
            self.image_item.setTransform(tr)
            self.plot_item.setXRange(0, freqs[-1], padding=0)
            self.plot_item.setYRange(0, self.history_len, padding=0)

        # Scroll: shift rows down, insert new sweep at row 0 (top = newest)
        self.buffer[1:] = self.buffer[:-1]
        self.buffer[0]  = magnitudes.astype(np.float32)

        # ImageItem expects shape (width, height) → transpose
        self.image_item.setImage(self.buffer.T, autoLevels=(self.row_counter < 3))

        self.row_counter += 1

    # ── Controls ─────────────────────────────────────────────────────────

    @Slot()
    def reset_history(self):
        self.buffer = None
        self.image_item.clear()
        self.row_counter = 0

    @Slot()
    def export_image(self):
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Export Waterfall Plot", "waterfall.png",
            "PNG Image (*.png);;JPEG Image (*.jpg)"
        )
        if filepath:
            pixmap = self.glw.grab()
            pixmap.save(filepath)
