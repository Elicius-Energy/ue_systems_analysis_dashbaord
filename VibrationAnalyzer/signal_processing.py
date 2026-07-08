import numpy as np
import scipy.signal as signal

def apply_iir_filter(samples: np.ndarray, fs: float, f_low: float = None, f_high: float = None, 
                     filter_type: str = "bandpass", order: int = 4) -> np.ndarray:
    """
    Applies an IIR Butterworth filter to the samples.
    - filter_type: "lowpass", "highpass", "bandpass", "bandstop" (notch)
    """
    nyq = 0.5 * fs
    
    if filter_type == "lowpass" and f_low is not None:
        b, a = signal.butter(order, f_low / nyq, btype='low')
    elif filter_type == "highpass" and f_high is not None:
        b, a = signal.butter(order, f_high / nyq, btype='high')
    elif filter_type == "bandpass" and f_low is not None and f_high is not None:
        b, a = signal.butter(order, [f_low / nyq, f_high / nyq], btype='band')
    elif filter_type == "notch" and f_low is not None:
        # For notch filter, we use f_low as center frequency, and set a bandwidth
        bw = 2.0  # 2 Hz bandwidth
        b, a = signal.iirnotch(f_low, Q=f_low/bw, fs=fs)
    else:
        return samples

    # Zero-phase filtering using filtfilt
    return signal.filtfilt(b, a, samples)

def hilbert_envelope(samples: np.ndarray) -> np.ndarray:
    """
    Computes the amplitude envelope using the Hilbert transform.
    """
    analytical_signal = signal.hilbert(samples)
    return np.abs(analytical_signal)

def real_cepstrum(samples: np.ndarray) -> np.ndarray:
    """
    Computes the Real Cepstrum of the signal.
    Useful for identifying periodicities (harmonics/sidebands).
    """
    # FFT
    spectrum = np.abs(np.fft.rfft(samples)) + 1e-12
    # Logarithm of magnitude spectrum
    log_spectrum = np.log(spectrum)
    # Inverse FFT of log spectrum
    cep = np.fft.irfft(log_spectrum)
    return cep

def compute_cwt(samples: np.ndarray, fs: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Computes Continuous Wavelet Transform (CWT) using the Morlet wavelet.
    Returns: (CWT coefficients, scales/frequencies)
    """
    # Generate scales corresponding to a sensible frequency range (e.g. 5 Hz to fs/3)
    f_min, f_max = 5.0, fs / 3.0
    num_scales = 30
    
    # Morlet frequency conversion: f = center_freq / scale
    # Using scipy.signal.morlet2, center_freq = 5.0 / (2 * pi)
    # Let's compute scales for target frequencies
    target_freqs = np.logspace(np.log10(f_min), np.log10(f_max), num_scales)
    # w0 = 5.0 is standard for morlet2
    w0 = 5.0
    scales = (w0 * fs) / (2 * np.pi * target_freqs)
    
    cwt_matrix = signal.cwt(samples, signal.morlet2, scales, w=w0)
    return np.abs(cwt_matrix), target_freqs

def integrate_accel_to_velocity(freqs: np.ndarray, magnitudes_g: np.ndarray) -> np.ndarray:
    """
    Integrates acceleration spectrum (in g) to velocity spectrum (in mm/s) in frequency domain.
    V(f) = (A(f) * 9806.65) / (2 * pi * f)
    """
    vel_magnitudes = np.zeros_like(magnitudes_g)
    # Avoid division by zero at DC component (f = 0)
    mask = freqs > 0.05
    # 9806.65 mm/s^2 per g
    vel_magnitudes[mask] = (magnitudes_g[mask] * 9806.65) / (2.0 * np.pi * freqs[mask])
    return vel_magnitudes

def calculate_statistics(samples: np.ndarray, fs: float, scale_g: float = 1e-6) -> dict:
    """
    Calculates detailed signal properties and statistical metrics.
    Inputs raw integer samples, converts them to physical acceleration in g.
    """
    # Convert raw to physical (g)
    g_samples = samples * scale_g
    
    mean_val = np.mean(g_samples)
    std_val = np.std(g_samples)
    var_val = np.var(g_samples)
    
    # De-trend for statistics
    ac_samples = g_samples - mean_val
    
    rms_val = np.sqrt(np.mean(ac_samples**2))
    peak_val = np.max(np.abs(ac_samples))
    peak_to_peak = np.max(ac_samples) - np.min(ac_samples)
    
    crest_factor = peak_val / rms_val if rms_val > 0 else 0
    
    # Moments for skewness and kurtosis
    m3 = np.mean(ac_samples**3)
    m4 = np.mean(ac_samples**4)
    
    skewness = m3 / (std_val**3) if std_val > 0 else 0
    kurtosis = m4 / (std_val**4) if std_val > 0 else 0  # Standard (Pearson) Kurtosis: normal dist = 3
    
    # Signal Entropy
    hist, bin_edges = np.histogram(ac_samples, bins=50, density=True)
    p = hist * np.diff(bin_edges)
    p = p[p > 0]
    entropy = -np.sum(p * np.log2(p)) if len(p) > 0 else 0
    
    # Calculate simple frequency metrics (THD, SNR, Noise floor)
    # Compute FFT
    fft_vals = np.fft.rfft(ac_samples)
    mags = np.abs(fft_vals) / len(ac_samples)
    mags[1:-1] *= 2.0
    
    # Noise floor (median of spectrum represents noise background)
    noise_floor = np.median(mags)
    
    # Peak index
    peak_idx = np.argmax(mags[1:]) + 1  # Skip DC
    signal_power = mags[peak_idx]**2
    
    # Harmonic frequencies indices
    harmonics_idx = []
    for h in range(2, 6):
        h_idx = peak_idx * h
        if h_idx < len(mags):
            # Check a small window around the index due to bin resolution
            w_idx = np.argmax(mags[max(0, h_idx-2):min(len(mags), h_idx+3)]) + max(0, h_idx-2)
            harmonics_idx.append(w_idx)
            
    harmonics_power = sum(mags[h]**2 for h in harmonics_idx)
    thd = np.sqrt(harmonics_power) / mags[peak_idx] if mags[peak_idx] > 0 else 0
    
    total_energy = np.sum(ac_samples**2)
    
    # SNR (excluding the peak and harmonics from noise power)
    noise_mask = np.ones_like(mags, dtype=bool)
    noise_mask[0] = False  # DC
    noise_mask[peak_idx] = False
    for h in harmonics_idx:
        noise_mask[h] = False
        
    noise_power = np.sum(mags[noise_mask]**2)
    snr = 10 * np.log10(signal_power / (noise_power + 1e-12)) if noise_power > 0 else 0

    return {
        "mean": mean_val,
        "std_dev": std_val,
        "variance": var_val,
        "rms": rms_val,
        "peak": peak_val,
        "peak_to_peak": peak_to_peak,
        "crest_factor": crest_factor,
        "skewness": skewness,
        "kurtosis": kurtosis,
        "entropy": entropy,
        "noise_floor": noise_floor,
        "snr": snr,
        "thd": thd,
        "total_energy": total_energy,
        "dc_offset": mean_val
    }
