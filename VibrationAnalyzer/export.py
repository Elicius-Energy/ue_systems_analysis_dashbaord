import os
import numpy as np
import matplotlib.pyplot as plt

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

def export_plot_to_file(filepath: str, freqs: np.ndarray, magnitudes: np.ndarray, 
                        title: str = "FFT Spectrum", xlabel: str = "Frequency (Hz)", 
                        ylabel: str = "Amplitude"):
    """
    Exports a professional static plot image using matplotlib.
    """
    plt.figure(figsize=(10, 6))
    plt.style.use('dark_background')
    
    # Plot formatting similar to UE Systems application
    plt.plot(freqs, magnitudes, color='#00ffcc', linewidth=1.0)
    plt.title(title, fontsize=14, color='white', pad=15)
    plt.xlabel(xlabel, fontsize=12, color='white')
    plt.ylabel(ylabel, fontsize=12, color='white')
    plt.grid(True, color='#1f2e46', linestyle='--', alpha=0.7)
    
    # Customize tick colors
    plt.tick_params(colors='white')
    
    # Save file
    plt.savefig(filepath, dpi=300, bbox_inches='tight', facecolor='#0b121e')
    plt.close()

def generate_pdf_report(filepath: str, packet: dict, stats: dict, bearing_info: dict = None) -> bool:
    """
    Generates a professional PDF analysis report containing header details and signal metrics.
    """
    if not REPORTLAB_AVAILABLE:
        # Fallback to creating a Markdown/Text report next to it
        txt_path = os.path.splitext(filepath)[0] + ".txt"
        with open(txt_path, "w", encoding='utf-8') as f:
            f.write(f"=== VIBRATION ANALYSIS REPORT ===\n")
            f.write(f"Device ID: {packet['device_id']}\n")
            f.write(f"Acquisition: {packet['acquisition_num']}\n")
            f.write(f"Timestamp: {packet['timestamp']}\n")
            f.write(f"Sample Rate: {packet['sample_rate_hz']} Hz\n\n")
            f.write(f"--- Statistics ---\n")
            for k, v in stats.items():
                f.write(f"{k.upper()}: {v:.6f}\n")
        return False

    doc = SimpleDocTemplate(filepath, pagesize=letter)
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'ReportTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        textColor=colors.HexColor('#0055ff'),
        spaceAfter=20
    )
    
    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=16,
        textColor=colors.HexColor('#1f2e46'),
        spaceBefore=15,
        spaceAfter=10
    )

    body_style = styles['Normal']

    story = []
    
    # Title
    story.append(Paragraph("Industrial Vibration Analysis Report", title_style))
    story.append(Spacer(1, 10))
    
    # Metadata Table
    meta_data = [
        [Paragraph("<b>Parameter</b>", body_style), Paragraph("<b>Value</b>", body_style)],
        ["Device ID", packet["device_id"]],
        ["Firmware Version", packet["fw_version"]],
        ["Acquisition Number", str(packet["acquisition_num"])],
        ["Timestamp", time_str_from_seconds(packet["timestamp"])],
        ["Sample Rate", f"{packet['sample_rate_hz']} Hz"],
        ["ADC Resolution", f"{packet['adc_resolution']} bits"],
        ["Board Temperature", f"{packet['board_temp_c']} °C"],
        ["Signal Health", f"{packet['signal_health']}/100"]
    ]
    
    t_meta = Table(meta_data, colWidths=[200, 300])
    t_meta.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f2f2f2')),
        ('BOTTOMPADDING', (0,0), (-1,0), 6),
        ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    
    story.append(Paragraph("Device Metadata", heading_style))
    story.append(t_meta)
    story.append(Spacer(1, 15))
    
    # Statistics Table
    stats_data = [
        [Paragraph("<b>Statistical Metric</b>", body_style), Paragraph("<b>Value</b>", body_style)],
        ["RMS (g)", f"{stats['rms']:.6f}"],
        ["Peak (g)", f"{stats['peak']:.6f}"],
        ["Peak-to-Peak (g)", f"{stats['peak_to_peak']:.6f}"],
        ["Crest Factor", f"{stats['crest_factor']:.2f}"],
        ["Kurtosis", f"{stats['kurtosis']:.2f}"],
        ["Skewness", f"{stats['skewness']:.2f}"],
        ["Signal Entropy", f"{stats['entropy']:.2f}"],
        ["THD (Total Harmonic Distortion)", f"{stats['thd'] * 100:.2f} %"],
        ["SNR (Signal-to-Noise Ratio)", f"{stats['snr']:.2f} dB"]
    ]
    
    t_stats = Table(stats_data, colWidths=[200, 300])
    t_stats.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f2f2f2')),
        ('BOTTOMPADDING', (0,0), (-1,0), 6),
        ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    
    story.append(Paragraph("Signal Statistics", heading_style))
    story.append(t_stats)
    story.append(Spacer(1, 15))
    
    # Bearing Details
    if bearing_info and bearing_info.get("BPFO", 0) > 0:
        bearing_data = [
            [Paragraph("<b>Fault Frequency</b>", body_style), Paragraph("<b>Calculated (Hz)</b>", body_style)],
            ["Shaft Rotational Speed", f"{bearing_info['shaft_hz']:.2f} Hz ({bearing_info['shaft_hz']*60:.0f} RPM)"],
            ["BPFO (Outer Race)", f"{bearing_info['BPFO']:.2f} Hz"],
            ["BPFI (Inner Race)", f"{bearing_info['BPFI']:.2f} Hz"],
            ["BSF (Ball Spin)", f"{bearing_info['BSF']:.2f} Hz"],
            ["FTF (Cage speed)", f"{bearing_info['FTF']:.2f} Hz"]
        ]
        t_bear = Table(bearing_data, colWidths=[200, 300])
        t_bear.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f2f2f2')),
            ('BOTTOMPADDING', (0,0), (-1,0), 6),
            ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
            ('PADDING', (0,0), (-1,-1), 6),
        ]))
        story.append(Paragraph("Calculated Bearing Fault Frequencies", heading_style))
        story.append(t_bear)

    # Build PDF
    doc.build(story)
    return True

def time_str_from_seconds(epoch: float) -> str:
    """Helper to convert epoch float to local time string"""
    import datetime
    dt = datetime.datetime.fromtimestamp(epoch)
    return dt.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

def save_to_wav(filepath: str, samples: np.ndarray, sample_rate: float, 
                start_sec: float = 0.0, duration_sec: float = None) -> bool:
    """
    Saves a slice of acceleration samples (in counts) as a WAV file.
    Normalizes samples to 16-bit signed PCM range.
    """
    import wave
    try:
        # Calculate sample indices based on sample rate
        start_idx = int(start_sec * sample_rate)
        if duration_sec is not None and duration_sec > 0:
            end_idx = int(start_idx + duration_sec * sample_rate)
        else:
            end_idx = len(samples)
            
        # Bounds checking
        start_idx = max(0, min(start_idx, len(samples) - 1))
        end_idx = max(start_idx + 1, min(end_idx, len(samples)))
        
        slice_data = samples[start_idx:end_idx]
        
        # Normalize to 16-bit integer range [-32768, 32767]
        max_val = np.max(np.abs(slice_data))
        if max_val > 0:
            normalized = (slice_data / max_val) * 32767
        else:
            normalized = slice_data
            
        int_data = normalized.astype(np.int16)
        
        with wave.open(filepath, 'wb') as w:
            w.setnchannels(1)  # Mono
            w.setsampwidth(2)  # 16-bit PCM = 2 bytes
            w.setframerate(int(sample_rate))
            w.writeframes(int_data.tobytes())
        return True
    except Exception as e:
        print(f"Error saving to WAV: {e}")
        return False

def load_from_wav(filepath: str) -> tuple[np.ndarray, float]:
    """
    Loads acceleration samples and sample rate from a WAV file.
    Scales the data so a full-scale signal aligns with 1.0 g peak amplitude.
    Returns: (raw_samples_int32, sample_rate)
    """
    import wave
    with wave.open(filepath, 'rb') as w:
        n_channels = w.getnchannels()
        sampwidth = w.getsampwidth()
        fs = w.getframerate()
        n_frames = w.getnframes()
        
        raw_bytes = w.readframes(n_frames)
        
        if sampwidth == 1:
            data = np.frombuffer(raw_bytes, dtype=np.uint8).astype(np.float32) - 128
        elif sampwidth == 2:
            data = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32)
        elif sampwidth == 4:
            data = np.frombuffer(raw_bytes, dtype=np.int32).astype(np.float32)
        else:
            raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")
            
        if n_channels > 1:
            data = data.reshape(-1, n_channels)[:, 0]
            
        # Scale WAV data (normally bounded by 16-bit limits) to raw count equivalents
        # 16-bit signed int max is 32768. We scale this to 1e6 counts so it converts to 1.0g peak.
        raw_counts = data * (1e6 / 32768.0)
        return raw_counts.astype(np.int32), float(fs)

