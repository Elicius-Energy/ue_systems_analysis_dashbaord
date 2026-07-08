import binascii

def crc32_standard(data: bytes) -> int:
    """
    Standard IEEE 802.3 CRC32 calculation (same as binascii.crc32).
    """
    return binascii.crc32(data) & 0xFFFFFFFF

def crc32_stm32(data: bytes, byteorder: str = 'big') -> int:
    """
    Simulates STM32 Hardware CRC32 peripheral.
    - Polynomial: 0x04C11DB7
    - Initial Value: 0xFFFFFFFF
    - Input: Not reflected (processed as 32-bit words)
    - Output: Not reflected
    - Final XOR: 0x00000000
    - Data length is padded with zero bytes to align to 32-bit boundaries.
    """
    crc = 0xFFFFFFFF
    # Pad to 4-byte boundaries
    padding = (4 - (len(data) % 4)) % 4
    padded = data + b'\x00' * padding

    # Process 32-bit words
    for i in range(0, len(padded), 4):
        word = int.from_bytes(padded[i:i+4], byteorder=byteorder)
        crc ^= word
        for _ in range(32):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
                
    return crc
