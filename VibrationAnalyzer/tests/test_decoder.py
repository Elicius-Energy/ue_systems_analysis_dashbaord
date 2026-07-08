import unittest
import struct
import numpy as np
import sys
import os

# Adjust paths to import modules under test
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from VibrationAnalyzer.packet_decoder import decode_packet, PacketDecodingError, HEADER_FORMAT, HEADER_SIZE
from VibrationAnalyzer.crc import crc32_standard

class TestPacketDecoder(unittest.TestCase):
    def setUp(self):
        self.sync_word = 0x55AA55AA
        self.header_version = 1
        self.device_id = "TEST-DEVICE-01"
        self.fw_version = "v1.0"
        self.acq_num = 42
        self.sec = 1700000000
        self.ms = 500
        self.fs = 2000
        self.num_samples = 128
        self.adc_res = 16
        self.gain = 1
        self.temp_c10 = 256  # 25.6 C
        self.acq_mode = 2
        self.health = 99
        
        # 128 samples of int32 (all zeros)
        self.samples = np.zeros(self.num_samples, dtype=np.int32)
        self.payload_bytes = self.samples.tobytes()
        
        self.header_bytes = struct.pack(
            HEADER_FORMAT,
            self.sync_word,
            self.header_version,
            self.device_id.encode().ljust(16, b'\x00'),
            self.fw_version.encode().ljust(8, b'\x00'),
            self.acq_num,
            self.sec,
            self.ms,
            self.fs,
            self.num_samples,
            self.adc_res,
            self.gain,
            self.temp_c10,
            self.acq_mode,
            self.health,
            b'\x00\x00'
        )
        
        self.body_bytes = self.header_bytes + self.payload_bytes
        self.crc_val = crc32_standard(self.body_bytes)
        self.footer_bytes = self.crc_val.to_bytes(4, byteorder='little')
        self.packet_bytes = self.body_bytes + self.footer_bytes

    def test_successful_decoding(self):
        decoded = decode_packet(self.packet_bytes)
        
        self.assertEqual(decoded["sync_word"], self.sync_word)
        self.assertEqual(decoded["device_id"], self.device_id)
        self.assertEqual(decoded["fw_version"], self.fw_version)
        self.assertEqual(decoded["acquisition_num"], self.acq_num)
        self.assertEqual(decoded["sample_rate_hz"], self.fs)
        self.assertEqual(decoded["num_samples"], self.num_samples)
        self.assertEqual(decoded["board_temp_c"], 25.6)
        self.assertEqual(decoded["signal_health"], self.health)
        self.assertEqual(len(decoded["samples"]), self.num_samples)
        np.testing.assert_array_equal(decoded["samples"], self.samples)

    def test_invalid_sync_word(self):
        # Corrupt sync word
        bad_header = struct.pack(
            HEADER_FORMAT,
            0xDEADC0DE,  # Bad sync
            self.header_version,
            self.device_id.encode().ljust(16, b'\x00'),
            self.fw_version.encode().ljust(8, b'\x00'),
            self.acq_num,
            self.sec,
            self.ms,
            self.fs,
            self.num_samples,
            self.adc_res,
            self.gain,
            self.temp_c10,
            self.acq_mode,
            self.health,
            b'\x00\x00'
        )
        bad_packet = bad_header + self.payload_bytes + self.footer_bytes
        with self.assertRaises(PacketDecodingError):
            decode_packet(bad_packet)

    def test_crc_failure(self):
        # Change last byte of CRC to corrupt it
        corrupted_packet = self.packet_bytes[:-1] + b'\xFF'
        with self.assertRaises(PacketDecodingError):
            decode_packet(corrupted_packet)

    def test_size_mismatch(self):
        # Truncate some samples from payload
        truncated_packet = self.packet_bytes[:-20]
        with self.assertRaises(PacketDecodingError):
            decode_packet(truncated_packet)

if __name__ == "__main__":
    unittest.main()
