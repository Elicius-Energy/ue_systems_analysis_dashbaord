from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QLabel, QLineEdit, QDialogButtonBox, QDoubleSpinBox, QSpinBox, QComboBox, QCheckBox, QFileDialog
from PySide6.QtCore import Slot

class MqttSettingsDialog(QDialog):
    def __init__(self, parent=None, broker="", port=1883, topic=""):
        super().__init__(parent)
        self.setWindowTitle("MQTT Connection Settings")
        self.resize(350, 250)
        self._init_ui(broker, port, topic)

    def _init_ui(self, broker, port, topic):
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        
        # Broker Host
        grid.addWidget(QLabel("Broker Host:"), 0, 0)
        self.txt_broker = QLineEdit(broker)
        grid.addWidget(self.txt_broker, 0, 1)
        
        # Port
        grid.addWidget(QLabel("Port:"), 1, 0)
        self.spn_port = QSpinBox()
        self.spn_port.setRange(1, 65535)
        self.spn_port.setValue(port)
        grid.addWidget(self.spn_port, 1, 1)

        # Topic
        grid.addWidget(QLabel("Topic:"), 2, 0)
        self.txt_topic = QLineEdit(topic)
        grid.addWidget(self.txt_topic, 2, 1)

        # Username (Optional)
        grid.addWidget(QLabel("Username:"), 3, 0)
        self.txt_user = QLineEdit()
        grid.addWidget(self.txt_user, 3, 1)

        # Password (Optional)
        grid.addWidget(QLabel("Password:"), 4, 0)
        self.txt_pass = QLineEdit()
        self.txt_pass.setEchoMode(QLineEdit.EchoMode.Password)
        grid.addWidget(self.txt_pass, 4, 1)

        layout.addLayout(grid)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_settings(self) -> dict:
        return {
            "broker": self.txt_broker.text().strip(),
            "port": self.spn_port.value(),
            "topic": self.txt_topic.text().strip(),
            "username": self.txt_user.text().strip() or None,
            "password": self.txt_pass.text().strip() or None
        }

class SettingsDialog(QDialog):
    """
    General Settings Dialog for Scaling factor, reference levels, etc.
    """
    def __init__(self, parent=None, scale=1e-6, crc="standard"):
        super().__init__(parent)
        self.setWindowTitle("System Settings")
        self.resize(350, 180)
        self._init_ui(scale, crc)

    def _init_ui(self, scale, crc):
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        
        # Scaling multiplier
        grid.addWidget(QLabel("Scaling Factor (counts to g):"), 0, 0)
        self.spn_scale = QDoubleSpinBox()
        self.spn_scale.setDecimals(8)
        self.spn_scale.setRange(1e-12, 10.0)
        self.spn_scale.setValue(scale)
        self.spn_scale.setSingleStep(1e-6)
        grid.addWidget(self.spn_scale, 0, 1)

        # CRC Mode
        grid.addWidget(QLabel("CRC Validation Mode:"), 1, 0)
        self.cmb_crc = QComboBox()
        self.cmb_crc.addItems(["standard", "stm32", "none"])
        self.cmb_crc.setCurrentText(crc)
        grid.addWidget(self.cmb_crc, 1, 1)

        layout.addLayout(grid)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_settings(self) -> dict:
        return {
            "scale": self.spn_scale.value(),
            "crc": self.cmb_crc.currentText()
        }

class ExportDialog(QDialog):
    def __init__(self, parent=None, total_duration_sec: float = 1.0):
        super().__init__(parent)
        self.total_duration_sec = total_duration_sec
        self.setWindowTitle("Export Data & Analysis")
        self.resize(350, 320)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        
        layout.addWidget(QLabel("<b>Select Export File Format:</b>"))
        
        self.cmb_format = QComboBox()
        self.cmb_format.addItems([
            "CSV Data (.csv)", 
            "JSON Data (.json)", 
            "HDF5 Data (.h5)", 
            "MATLAB File (.mat)", 
            "Raw Binary (.bin)", 
            "Audio WAV File (.wav)",
            "Diagnostic PDF Report (.pdf)"
        ])
        layout.addWidget(self.cmb_format)
        
        # Audio duration group
        self.grp_duration = QGroupBox("WAV Audio Duration Selection")
        self.grp_duration.setEnabled(False)  # Enabled only for WAV
        grid_dur = QGridLayout(self.grp_duration)
        
        self.chk_subset = QCheckBox("Export specific duration")
        grid_dur.addWidget(self.chk_subset, 0, 0, 1, 2)
        
        grid_dur.addWidget(QLabel("Start Time (s):"), 1, 0)
        self.spn_start = QDoubleSpinBox()
        self.spn_start.setDecimals(2)
        self.spn_start.setRange(0.0, max(0.0, self.total_duration_sec - 0.01))
        self.spn_start.setValue(0.0)
        self.spn_start.setEnabled(False)
        grid_dur.addWidget(self.spn_start, 1, 1)
        
        grid_dur.addWidget(QLabel("Duration (s):"), 2, 0)
        self.spn_dur = QDoubleSpinBox()
        self.spn_dur.setDecimals(2)
        self.spn_dur.setRange(0.01, self.total_duration_sec)
        self.spn_dur.setValue(self.total_duration_sec)
        self.spn_dur.setEnabled(False)
        grid_dur.addWidget(self.spn_dur, 2, 1)
        
        layout.addWidget(self.grp_duration)
        
        self.chk_open_folder = QCheckBox("Open destination folder after export")
        self.chk_open_folder.setChecked(True)
        layout.addWidget(self.chk_open_folder)
        
        layout.addSpacing(10)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # Connect event triggers
        self.cmb_format.currentTextChanged.connect(self._on_format_changed)
        self.chk_subset.toggled.connect(self._on_subset_toggled)

    @Slot(str)
    def _on_format_changed(self, text):
        is_wav = ".wav" in text.lower()
        self.grp_duration.setEnabled(is_wav)

    @Slot(bool)
    def _on_subset_toggled(self, checked):
        self.spn_start.setEnabled(checked)
        self.spn_dur.setEnabled(checked)

    def get_export_settings(self) -> tuple[str, bool, bool, float, float]:
        text = self.cmb_format.currentText()
        ext = ".csv"
        if "JSON" in text:
            ext = ".json"
        elif "HDF5" in text:
            ext = ".h5"
        elif "MATLAB" in text:
            ext = ".mat"
        elif "Binary" in text:
            ext = ".bin"
        elif "WAV" in text:
            ext = ".wav"
        elif "PDF" in text:
            ext = ".pdf"
            
        return (ext, 
                self.chk_open_folder.isChecked(), 
                self.chk_subset.isChecked() if ".wav" in ext else False,
                self.spn_start.value(),
                self.spn_dur.value())

