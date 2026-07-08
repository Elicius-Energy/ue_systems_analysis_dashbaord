from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QGroupBox, QCheckBox, QLabel, QDoubleSpinBox, QPushButton, QColorDialog
from PySide6.QtCore import Signal, Slot
from PySide6.QtGui import QColor

class CursorControlsWidget(QWidget):
    # Signals emitted when UI states change
    sig_cursor_a_toggled = Signal(bool)
    sig_cursor_b_toggled = Signal(bool)
    sig_lock_toggled = Signal(bool)
    
    sig_harmonics_toggled = Signal(bool)
    sig_fundamental_changed = Signal(float)
    sig_harmonics_color_changed = Signal(QColor)

    def __init__(self):
        super().__init__()
        self.harmonic_color = QColor("#ffaa00")  # Default Orange
        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(10)

        # 1. Cursor Selection Group
        grp_cursor_sel = QGroupBox("Cursor Controls", self)
        v_lay_sel = QVBoxLayout(grp_cursor_sel)
        self.chk_cursor_a = QCheckBox("Enable Cursor A", grp_cursor_sel)
        self.chk_cursor_b = QCheckBox("Enable Cursor B", grp_cursor_sel)
        self.chk_lock = QCheckBox("Lock Delta", grp_cursor_sel)
        self.chk_lock.setEnabled(False)  # Only lock when both enabled
        
        v_lay_sel.addWidget(self.chk_cursor_a)
        v_lay_sel.addWidget(self.chk_cursor_b)
        v_lay_sel.addWidget(self.chk_lock)
        layout.addWidget(grp_cursor_sel)

        # 2. Measurements Group
        grp_measure = QGroupBox("Measurements", self)
        h_lay_measure = QHBoxLayout(grp_measure)
        
        # Cursor A details
        self.lbl_cursor_a = QLabel("<b>Cursor A:</b><br>X: --<br>Y: --", grp_measure)
        self.lbl_cursor_a.setMinimumWidth(120)
        h_lay_measure.addWidget(self.lbl_cursor_a)
        
        # Cursor B details
        self.lbl_cursor_b = QLabel("<b>Cursor B:</b><br>X: --<br>Y: --", grp_measure)
        self.lbl_cursor_b.setMinimumWidth(120)
        h_lay_measure.addWidget(self.lbl_cursor_b)
        
        # Delta details
        self.lbl_delta = QLabel("<b>Delta:</b><br>dX: --<br>dY: --", grp_measure)
        self.lbl_delta.setMinimumWidth(120)
        h_lay_measure.addWidget(self.lbl_delta)
        layout.addWidget(grp_measure)

        # 3. Harmonic Marker Group
        grp_harmonics = QGroupBox("Harmonic Markers", self)
        h_lay_har = QHBoxLayout(grp_harmonics)
        
        self.chk_har_enable = QCheckBox("Enable Harmonics", grp_harmonics)
        h_lay_har.addWidget(self.chk_har_enable)
        
        h_lay_har.addWidget(QLabel("Fund (Hz):", grp_harmonics))
        self.spn_fund = QDoubleSpinBox(grp_harmonics)
        self.spn_fund.setRange(0.1, 20000.0)
        self.spn_fund.setValue(10.0)
        self.spn_fund.setSingleStep(1.0)
        self.spn_fund.setDecimals(2)
        h_lay_har.addWidget(self.spn_fund)
        
        self.btn_color = QPushButton("Color", grp_harmonics)
        self.btn_color.setStyleSheet(f"background-color: {self.harmonic_color.name()}; color: black; font-weight: bold;")
        h_lay_har.addWidget(self.btn_color)
        
        layout.addWidget(grp_harmonics)

        # Connections
        self.chk_cursor_a.toggled.connect(self._on_cursor_a_toggled)
        self.chk_cursor_b.toggled.connect(self._on_cursor_b_toggled)
        self.chk_lock.toggled.connect(self.sig_lock_toggled.emit)
        
        self.chk_har_enable.toggled.connect(self.sig_harmonics_toggled.emit)
        self.spn_fund.valueChanged.connect(self.sig_fundamental_changed.emit)
        self.btn_color.clicked.connect(self._on_color_clicked)

    def _on_cursor_a_toggled(self, checked):
        self.chk_lock.setEnabled(checked and self.chk_cursor_b.isChecked())
        self.sig_cursor_a_toggled.emit(checked)

    def _on_cursor_b_toggled(self, checked):
        self.chk_lock.setEnabled(checked and self.chk_cursor_a.isChecked())
        self.sig_cursor_b_toggled.emit(checked)

    def _on_color_clicked(self):
        color = QColorDialog.getColor(self.harmonic_color, self, "Select Harmonic Line Color")
        if color.isValid():
            self.harmonic_color = color
            self.btn_color.setStyleSheet(f"background-color: {color.name()}; color: black; font-weight: bold;")
            self.sig_harmonics_color_changed.emit(color)

    @Slot(float, float, str)
    def update_cursor_a(self, x: float, y: float, x_unit: str = "Hz", y_unit: str = "g"):
        if self.chk_cursor_a.isChecked():
            self.lbl_cursor_a.setText(f"<b>Cursor A:</b><br>X: {x:.2f} {x_unit}<br>Y: {y:.4f} {y_unit}")
        else:
            self.lbl_cursor_a.setText("<b>Cursor A:</b><br>X: --<br>Y: --")

    @Slot(float, float, str)
    def update_cursor_b(self, x: float, y: float, x_unit: str = "Hz", y_unit: str = "g"):
        if self.chk_cursor_b.isChecked():
            self.lbl_cursor_b.setText(f"<b>Cursor B:</b><br>X: {x:.2f} {x_unit}<br>Y: {y:.4f} {y_unit}")
        else:
            self.lbl_cursor_b.setText("<b>Cursor B:</b><br>X: --<br>Y: --")

    @Slot(float, float, str)
    def update_delta(self, dx: float, dy: float, x_unit: str = "Hz", y_unit: str = "g"):
        if self.chk_cursor_a.isChecked() and self.chk_cursor_b.isChecked():
            self.lbl_delta.setText(f"<b>Delta:</b><br>dX: {dx:.2f} {x_unit}<br>dY: {dy:.4f} {y_unit}")
        else:
            self.lbl_delta.setText("<b>Delta:</b><br>dX: --<br>dY: --")
            
    def clear_delta(self):
        self.lbl_delta.setText("<b>Delta:</b><br>dX: --<br>dY: --")
