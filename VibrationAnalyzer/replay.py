import time
from PySide6.QtCore import QThread, Signal
from .database import load_packets_from_db

class ReplayThread(QThread):
    # Signals to communicate with GUI
    sig_packet_received = Signal(dict)
    sig_playback_finished = Signal()
    sig_index_changed = Signal(int, int)  # current_index, total_count

    def __init__(self, db_path: str, session_id: str):
        super().__init__()
        self.db_path = db_path
        self.session_id = session_id
        self.packets = []
        self.current_idx = 0
        self.playback_speed = 1.0  # multiplier: 1.0 = real-time (matching timestamps or 1s intervals)
        self.is_running = False
        self.is_paused = False
        self.loop = False

    def load_data(self) -> bool:
        """
        Loads session packets from database.
        """
        try:
            self.packets = load_packets_from_db(self.db_path, self.session_id)
            self.current_idx = 0
            return len(self.packets) > 0
        except Exception as e:
            print(f"Error loading replay data: {e}")
            return False

    def set_speed(self, speed: float):
        self.playback_speed = speed

    def set_index(self, index: int):
        if 0 <= index < len(self.packets):
            self.current_idx = index
            self.sig_index_changed.emit(self.current_idx, len(self.packets))

    def pause(self):
        self.is_paused = True

    def resume(self):
        self.is_paused = False

    def stop_replay(self):
        self.is_running = False
        self.wait()

    def run(self):
        self.is_running = True
        self.is_paused = False
        
        if not self.packets:
            if not self.load_data():
                self.sig_playback_finished.emit()
                return

        total_packets = len(self.packets)
        
        while self.is_running:
            if self.is_paused:
                self.msleep(100)
                continue

            if self.current_idx >= total_packets:
                if self.loop:
                    self.current_idx = 0
                else:
                    self.is_running = False
                    break

            packet = self.packets[self.current_idx]
            
            # Emit data to GUI
            self.sig_packet_received.emit(packet)
            self.sig_index_changed.emit(self.current_idx, total_packets)
            
            # Determine delay
            # Standard delay matches the relative timestamps between packets
            if self.current_idx < total_packets - 1:
                next_packet = self.packets[self.current_idx + 1]
                time_diff = next_packet["timestamp"] - packet["timestamp"]
                # Safeguard against negative or massive delays
                if time_diff <= 0 or time_diff > 10:
                    time_diff = 1.0  # Default 1 second delay
            else:
                time_diff = 1.0
                
            delay = time_diff / self.playback_speed
            
            # Sleep in chunks to allow fast response to pause/stop commands
            slept = 0.0
            chunk = 0.05
            while self.is_running and not self.is_paused and slept < delay:
                self.msleep(int(chunk * 1000))
                slept += chunk

            if not self.is_paused:
                self.current_idx += 1

        self.sig_playback_finished.emit()
