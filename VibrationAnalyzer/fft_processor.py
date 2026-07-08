import numpy as np
import scipy.signal.windows as windows

def get_window_and_acf(n_samples: int, window_name: str):
    """
    Returns the window array of length n_samples and its Amplitude Correction Factor (ACF).
    """
    name = window_name.lower().replace(" ", "")
    if name == "rectangular" or name == "none":
        win = np.ones(n_samples)
    elif name == "hanning" or name == "hann":
        win = windows.hann(n_samples)
    elif name == "hamming":
        win = windows.hamming(n_samples)
    elif name == "blackman":
        win = windows.blackman(n_samples)
    elif name == "flattop":
        win = windows.flattop(n_samples)
    else:
        win = np.ones(n_samples)
    
    # ACF = 1 / mean(window) = N / sum(window)
    sum_win = np.sum(win)
    acf = n_samples / sum_win if sum_win > 0 else 1.0
    return win, acf

def compute_fft(samples: np.ndarray, sample_rate: float, window_name: str = "Hanning", 
                zero_padding_len: int = None) -> tuple[np.ndarray, np.ndarray]:
    """
    Computes the single-sided FFT of the samples.
    Applies windowing and Amplitude Correction.
    Pads with zeros to zero_padding_len if provided.
    Returns: (frequencies, magnitudes)
    """
    n_original = len(samples)
    
    # 1. Apply Window
    win, acf = get_window_and_acf(n_original, window_name)
    windowed = samples * win
    
    # 2. Zero padding
    if zero_padding_len is not None and zero_padding_len > n_original:
        n_fft = zero_padding_len
        # Pad with zeros
        padded = np.zeros(n_fft)
        padded[:n_original] = windowed
    else:
        n_fft = n_original
        padded = windowed

    # 3. Compute RFFT
    fft_vals = np.fft.rfft(padded)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)
    
    # 4. Compute Amplitude (single-sided magnitude)
    # Division by n_original (not n_fft) to preserve amplitude calibration.
    magnitudes = np.abs(fft_vals) / n_original
    
    # Double the magnitude for single-sided (except DC and Nyquist)
    magnitudes[1:-1] *= 2.0
    
    # Apply Amplitude Correction Factor (ACF)
    magnitudes *= acf
    
    return freqs, magnitudes

class SpectralAverager:
    def __init__(self, mode: str = "None", size: int = 10, alpha: float = 0.2):
        self.mode = mode.lower().replace(" ", "")
        self.size = size
        self.alpha = alpha  # For exponential averaging
        self.history = []
        self.peak_hold_spectrum = None
        
    def reset(self):
        self.history.clear()
        self.peak_hold_spectrum = None
        
    def set_mode(self, mode: str):
        new_mode = mode.lower().replace(" ", "")
        if new_mode != self.mode:
            self.mode = new_mode
            self.reset()
            
    def update(self, magnitudes: np.ndarray) -> np.ndarray:
        if self.mode == "none":
            return magnitudes
            
        if self.mode == "peakhold":
            if self.peak_hold_spectrum is None or len(self.peak_hold_spectrum) != len(magnitudes):
                self.peak_hold_spectrum = np.copy(magnitudes)
            else:
                self.peak_hold_spectrum = np.maximum(self.peak_hold_spectrum, magnitudes)
            return self.peak_hold_spectrum
            
        if self.mode == "linear":
            self.history.append(magnitudes)
            if len(self.history) > self.size:
                self.history.pop(0)
            return np.mean(self.history, axis=0)
            
        if self.mode == "exponential":
            if len(self.history) == 0 or len(self.history[0]) != len(magnitudes):
                self.history = [np.copy(magnitudes)]
                return magnitudes
            else:
                avg = self.alpha * magnitudes + (1 - self.alpha) * self.history[0]
                self.history[0] = avg
                return avg
                
        return magnitudes
