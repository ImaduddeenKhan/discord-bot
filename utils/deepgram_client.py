from deepgram import DeepgramClient, PrerecordedOptions
from config import Config
import os

class DeepgramTranscriber:
    def __init__(self):
        self.client = DeepgramClient(Config.DEEPGRAM_KEY)
    
    async def transcribe_batch(self, audio_file_path: str, channel_name: str):
        """Batch transcription with speaker diarization - SDK v3.11+ Compatible"""
        with open(audio_file_path, 'rb') as audio_file:
            source = {"buffer": audio_file, "mimetype": "audio/wav"}
            
            # WRAP OPTIONS IN PrerecordedOptions
            options = PrerecordedOptions(
                model=Config.DEEPGRAM_MODEL,  # nova-3-general
                language=Config.DEEPGRAM_LANGUAGE,  # es
                diarize=True,
                smart_format=True,
                utterance_end_ms=1000
            )
            
            # CORRECT SYNTAX for v3.x
            response = self.client.listen.rest.v("1").transcribe_file(
                source, 
                options
            )
        
        # Format with speaker names
        transcript = self.format_speaker_transcript(response.results, channel_name)
        return {
            'full_transcript': response.results.full_transcript if hasattr(response.results, 'full_transcript') else "",
            'structured': transcript,
            'word_count': len(response.results.full_transcript.split()) if hasattr(response.results, 'full_transcript') else 0,
            'channel': channel_name,
            'speaker_count': len(response.results.channel_labels) if hasattr(response.results, 'channel_labels') else 1,
            'metadata': response.metadata if hasattr(response, 'metadata') else {}
        }
    
    def format_speaker_transcript(self, results, channel_name):
        """Format transcript with speaker labels"""
        transcript = []
        
        # Handle different response structures
        if hasattr(results, 'utterances') and results.utterances:
            for utterance in results.utterances:
                speaker_id = utterance.channel or "Speaker"
                transcript.append({
                    "speaker": f"{speaker_id}@{channel_name}",
                    "text": utterance.transcript,
                    "start": getattr(utterance, 'start_word', 0),
                    "end": getattr(utterance, 'end_word', 0)
                })
        else:
            # Fallback for basic transcript
            transcript.append({
                "speaker": f"Speaker@{channel_name}",
                "text": results.full_transcript if hasattr(results, 'full_transcript') else "No transcript",
                "start": 0,
                "end": 0
            })
        
        return transcript
