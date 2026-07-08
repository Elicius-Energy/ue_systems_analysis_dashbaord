import numpy as np

def calculate_bearing_frequencies(rpm: float, n_balls: int, ball_diameter: float, 
                                 pitch_diameter: float, contact_angle_deg: float) -> dict:
    """
    Calculates Bearing Fault Frequencies:
    - BPFO (Ball Pass Frequency Outer race)
    - BPFI (Ball Pass Frequency Inner race)
    - BSF (Ball Spin Frequency)
    - FTF (Fundamental Train Frequency)

    Inputs:
    - rpm: Shaft rotational speed in RPM
    - n_balls: Number of rolling elements
    - ball_diameter: Diameter of ball/roller (mm or same unit as pitch_diameter)
    - pitch_diameter: Pitch diameter of bearing (mm or same unit as ball_diameter)
    - contact_angle_deg: Contact angle in degrees

    Returns:
    - Dict with fundamental frequencies and their harmonics (up to 10X)
    """
    f_s = rpm / 60.0  # Shaft speed in Hz
    
    # Check boundary cases to prevent division by zero or negative angles
    if pitch_diameter <= 0 or ball_diameter <= 0 or n_balls <= 0:
        return {
            "shaft_hz": f_s,
            "BPFO": 0.0, "BPFI": 0.0, "BSF": 0.0, "FTF": 0.0,
            "harmonics": {"BPFO": [], "BPFI": [], "BSF": [], "FTF": [], "shaft": []}
        }
        
    angle_rad = np.radians(contact_angle_deg)
    d_over_D = ball_diameter / pitch_diameter
    cos_angle = np.cos(angle_rad)
    
    # Calculate fundamental frequencies
    ftf = f_s * 0.5 * (1.0 - d_over_D * cos_angle)
    bpfo = f_s * 0.5 * n_balls * (1.0 - d_over_D * cos_angle)
    bpfi = f_s * 0.5 * n_balls * (1.0 + d_over_D * cos_angle)
    bsf = f_s * 0.5 * (pitch_diameter / ball_diameter) * (1.0 - (d_over_D * cos_angle)**2)
    
    # Generate harmonics (1X to 10X)
    harmonics = {
        "shaft": [f_s * h for h in range(1, 11)],
        "FTF": [ftf * h for h in range(1, 11)],
        "BPFO": [bpfo * h for h in range(1, 11)],
        "BPFI": [bpfi * h for h in range(1, 11)],
        "BSF": [bsf * h for h in range(1, 11)]
    }
    
    return {
        "shaft_hz": f_s,
        "BPFO": bpfo,
        "BPFI": bpfi,
        "BSF": bsf,
        "FTF": ftf,
        "harmonics": harmonics
    }
