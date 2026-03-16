import discord
from pydub import AudioSegment
import io
import os
import numpy as np
from utils.vad_detector import VADDetector

class AudioProcessor:
    @staticmethod
    def save_discord_audio(sink, session_id: str, channel_id: str):
        """Convert Discord sink to WAV"""
        audio_data = sink.audio_data.getvalue()
        
        # Convert PCM to WAV
        audio = AudioSegment(
            audio_data,
            frame_rate=48000,
            sample_width=2,
            channels=2
        )
        
        wav_io = io.BytesIO()
        audio.export(wav_io, format="wav")
        wav_io.seek(0)
        
        filename = f"temp/{session_id}_{channel_id}.wav"
        os.makedirs("temp", exist_ok=True)
        
        with open(filename, 'wb') as f:
            f.write(wav_io.read())
        
        return filename
