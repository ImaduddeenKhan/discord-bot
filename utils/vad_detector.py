import numpy as np
import torch

class VADDetector:
    def __init__(self):
        # Simple energy-based VAD (replace with silero-vad for production)
        self.threshold = 0.02
    
    def is_speech(self, audio_data: bytes) -> bool:
        """Simple VAD using audio energy"""
        samples = np.frombuffer(audio_data, np.int16).astype(np.float32) / 32768.0
        energy = np.sqrt(np.mean(samples**2))
        return energy > self.threshold
