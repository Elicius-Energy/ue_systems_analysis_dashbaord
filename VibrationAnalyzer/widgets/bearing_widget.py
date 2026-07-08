from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel, QDoubleSpinBox, QSpinBox, QCheckBox
from PySide6.QtCore import Signal, Slot
from ..bearing_analysis import calculate_bearing_frequencies

class BearingWidget(QWidget):
    # Signal emitted when frequencies are recalculated
    # Emits the raw calculated bearing frequencies dictionary
    sig_frequencies_updated = Signal(dict)
    # Signal to update which overlay traces to render on FFT
    # Emits: (key_name, is_visible) e.g., ("BPFO", True)
    sig_overlay_toggled = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self._init_ui()
        self.recalculate()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(10)

        # 1. Inputs Group
        grp_inputs = QGroupBox("Bearing Geometry", self)
        grid_in = QGridLayout(grp_inputs)
        
        # RPM
        grid_in.addWidget(QLabel("Shaft RPM:", grp_inputs), 0, 0)
        self.spn_rpm = QDoubleSpinBox(grp_inputs)
        self.spn_rpm.setRange(1.0, 100000.0)
        self.spn_rpm.setValue(1750.0)
        self.spn_rpm.setSingleStep(50.0)
        grid_in.addWidget(self.spn_rpm, 0, 1)

        # Number of Balls
        grid_in.addWidget(QLabel("No. of Balls (N):", grp_inputs), 1, 0)
        self.spn_balls = QSpinBox(grp_inputs)
        self.spn_balls.setRange(1, 100)
        self.spn_balls.setValue(9)
        grid_in.addWidget(self.spn_balls, 1, 1)

        # Ball Diameter
        grid_in.addWidget(QLabel("Ball Diam (d) mm:", grp_inputs), 2, 0)
        self.spn_ball_d = QDoubleSpinBox(grp_inputs)
        self.spn_ball_d.setRange(0.1, 1000.0)
        self.spn_ball_d.setValue(7.5)
        self.spn_ball_d.setSingleStep(0.5)
        grid_in.addWidget(self.spn_ball_d, 2, 1)

        # Pitch Diameter
        grid_in.addWidget(QLabel("Pitch Diam (D) mm:", grp_inputs), 3, 0)
        self.spn_pitch_d = QDoubleSpinBox(grp_inputs)
        self.spn_pitch_d.setRange(0.1, 5000.0)
        self.spn_pitch_d.setValue(39.0)
        self.spn_pitch_d.setSingleStep(1.0)
        grid_in.addWidget(self.spn_pitch_d, 3, 1)

        # Contact Angle
        grid_in.addWidget(QLabel("Contact Angle (°):", grp_inputs), 4, 0)
        self.spn_angle = QDoubleSpinBox(grp_inputs)
        self.spn_angle.setRange(0.0, 90.0)
        self.spn_angle.setValue(0.0)
        self.spn_angle.setSingleStep(1.0)
        grid_in.addWidget(self.spn_angle, 4, 1)

        layout.addWidget(grp_inputs)

        # 2. Outputs Group
        grp_outputs = QGroupBox("Fault Frequencies", self)
        grid_out = QGridLayout(grp_outputs)
        
        # Headers
        grid_out.addWidget(QLabel("<b>Overlay</b>", grp_outputs), 0, 0)
        grid_out.addWidget(QLabel("<b>Fault</b>", grp_outputs), 0, 1)
        grid_out.addWidget(QLabel("<b>Freq (Hz)</b>", grp_outputs), 0, 2)

        # Shaft
        self.chk_shaft = QCheckBox(grp_outputs)
        self.lbl_shaft_val = QLabel("29.17", grp_outputs)
        grid_out.addWidget(self.chk_shaft, 1, 0)
        grid_out.addWidget(QLabel("1X Shaft", grp_outputs), 1, 1)
        grid_out.addWidget(self.lbl_shaft_val, 1, 2)

        # BPFO
        self.chk_bpfo = QCheckBox(grp_outputs)
        self.lbl_bpfo_val = QLabel("0.00", grp_outputs)
        grid_out.addWidget(self.chk_bpfo, 2, 0)
        grid_out.addWidget(QLabel("BPFO", grp_outputs), 2, 1)
        grid_out.addWidget(self.lbl_bpfo_val, 2, 2)

        # BPFI
        self.chk_bpfi = QCheckBox(grp_outputs)
        self.lbl_bpfi_val = QLabel("0.00", grp_outputs)
        grid_out.addWidget(self.chk_bpfi, 3, 0)
        grid_out.addWidget(QLabel("BPFI", grp_outputs), 3, 1)
        grid_out.addWidget(self.lbl_bpfi_val, 3, 2)

        # BSF
        self.chk_bsf = QCheckBox(grp_outputs)
        self.lbl_bsf_val = QLabel("0.00", grp_outputs)
        grid_out.addWidget(self.chk_bsf, 4, 0)
        grid_out.addWidget(QLabel("BSF", grp_outputs), 4, 1)
        grid_out.addWidget(self.lbl_bsf_val, 4, 2)

        # FTF
        self.chk_ftf = QCheckBox(grp_outputs)
        self.lbl_ftf_val = QLabel("0.00", grp_outputs)
        grid_out.addWidget(self.chk_ftf, 5, 0)
        grid_out.addWidget(QLabel("FTF", grp_outputs), 5, 1)
        grid_out.addWidget(self.lbl_ftf_val, 5, 2)

        layout.addWidget(grp_outputs)
        layout.addStretch()

        # Connect slots
        self.spn_rpm.valueChanged.connect(self.recalculate)
        self.spn_balls.valueChanged.connect(self.recalculate)
        self.spn_ball_d.valueChanged.connect(self.recalculate)
        self.spn_pitch_d.valueChanged.connect(self.recalculate)
        self.spn_angle.valueChanged.connect(self.recalculate)

        self.chk_shaft.toggled.connect(lambda checked: self.sig_overlay_toggled.emit("shaft", checked))
        self.chk_bpfo.toggled.connect(lambda checked: self.sig_overlay_toggled.emit("BPFO", checked))
        self.chk_bpfi.toggled.connect(lambda checked: self.sig_overlay_toggled.emit("BPFI", checked))
        self.chk_bsf.toggled.connect(lambda checked: self.sig_overlay_toggled.emit("BSF", checked))
        self.chk_ftf.toggled.connect(lambda checked: self.sig_overlay_toggled.emit("FTF", checked))

    @Slot()
    def recalculate(self):
        rpm = self.spn_rpm.value()
        balls = self.spn_balls.value()
        ball_d = self.spn_ball_d.value()
        pitch_d = self.spn_pitch_d.value()
        angle = self.spn_angle.value()
        
        freqs = calculate_bearing_frequencies(rpm, balls, ball_d, pitch_d, angle)
        
        self.lbl_shaft_val.setText(f"{freqs['shaft_hz']:.2f}")
        self.lbl_bpfo_val.setText(f"{freqs['BPFO']:.2f}")
        self.lbl_bpfi_val.setText(f"{freqs['BPFI']:.2f}")
        self.lbl_bsf_val.setText(f"{freqs['BSF']:.2f}")
        self.lbl_ftf_val.setText(f"{freqs['FTF']:.2f}")
        
        self.sig_frequencies_updated.emit(freqs)

    def get_current_bearing_frequencies(self) -> dict:
        rpm = self.spn_rpm.value()
        balls = self.spn_balls.value()
        ball_d = self.spn_ball_d.value()
        pitch_d = self.spn_pitch_d.value()
        angle = self.spn_angle.value()
        return calculate_bearing_frequencies(rpm, balls, ball_d, pitch_d, angle)
