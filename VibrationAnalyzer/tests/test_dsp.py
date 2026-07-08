import unittest
import numpy as np
import sys
import os

# Adjust paths to import modules under test
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from VibrationAnalyzer.fft_processor import compute_fft
from VibrationAnalyzer.signal_processing import calculate_statistics

class TestDspProcessor(unittest.TestCase):
    def test_sine_statistics(self):
        # Generate 1000 Hz sample rate, 1000 samples (1 sec) of pure 50 Hz sine wave
        fs = 1000.0
        t = np.arange(1000) / fs
        freq = 50.0
        amplitude = 2.0  # Peak amplitude of 2.0 g (when scaled)
        
        # Scale is 1e-6 (micro-g), so raw value of 1.0 g = 1,000,000 counts
        raw_amplitude = amplitude / 1e-6
        raw_samples = (raw_amplitude * np.sin(2.0 * np.pi * freq * t)).astype(np.int32)
        
        stats = calculate_statistics(raw_samples, fs, scale_g=1e-6)
        
        # Expected RMS of pure sine wave = Peak / sqrt(2) = 2.0 / 1.4142 = 1.4142
        self.assertAlmostEqual(stats["rms"], amplitude / np.sqrt(2.0), places=3)
        
        # Expected Peak = 2.0
        self.assertAlmostEqual(stats["peak"], amplitude, places=3)
        
        # Expected Peak-to-Peak = 4.0
        self.assertAlmostEqual(stats["peak_to_peak"], 2 * amplitude, places=3)
        
        # Expected Crest Factor = sqrt(2) = 1.414
        self.assertAlmostEqual(stats["crest_factor"], np.sqrt(2.0), places=2)
        
        # Expected Mean = 0.0
        self.assertAlmostEqual(stats["mean"], 0.0, places=3)

    def test_fft_peak_frequency(self):
        # Generate 1000 Hz sample rate, 1000 samples, 50 Hz sine wave
        fs = 1000.0
        t = np.arange(1000) / fs
        freq = 50.0
        raw_samples = (1000000.0 * np.sin(2.0 * np.pi * freq * t)).astype(np.int32)
        
        # Scale to g
        g_samples = raw_samples * 1e-6
        
        # Compute FFT using rectangular window to keep peaks exact
        freqs, mags = compute_fft(g_samples, fs, "rectangular")
        
        # Find frequency index with max amplitude
        peak_idx = np.argmax(mags)
        peak_freq = freqs[peak_idx]
        
        # Peak frequency should be exactly 50.0 Hz
        self.assertEqual(peak_freq, freq)
        
        # Amplitude at 50 Hz should match original sine amplitude (1.0 g)
        self.assertAlmostEqual(mags[peak_idx], 1.0, places=3)

if __name__ == "__main__":
    unittest.main()
