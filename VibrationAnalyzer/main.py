import sys
import os
import logging
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

# Add the parent directory of VibrationAnalyzer to sys.path
# to allow relative imports within the module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from VibrationAnalyzer.ui.main_window import MainWindow

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("vibration_analyzer.log", mode='w', encoding='utf-8')
        ]
    )

def main():
    setup_logging()
    logger = logging.getLogger("VibrationAnalyzer")
    logger.info("Initializing Vibration Analyzer...")

    # PySide6 High-DPI Support configuration
    # Set fallback attributes for older systems if necessary
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    
    app = QApplication(sys.argv)
    app.setApplicationName("Industrial Vibration Analyzer")
    app.setApplicationVersion("1.0.0")

    # Load stylesheet
    qss_path = os.path.join(os.path.dirname(__file__), "themes", "dark_style.qss")
    if os.path.exists(qss_path):
        with open(qss_path, "r", encoding='utf-8') as f:
            app.setStyleSheet(f.read())
            logger.info("Applied custom dark stylesheet.")
    else:
        logger.warning(f"Theme stylesheet not found at: {qss_path}")

    # Launch GUI
    window = MainWindow()
    window.show()
    logger.info("Dashboard Window launched successfully.")
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
