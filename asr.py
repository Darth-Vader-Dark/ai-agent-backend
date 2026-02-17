import os
import io
import wave
from groq import AsyncGroq

class ASRHandler:
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")
        if not self.api_key:
            print("Warning: GROQ_API_KEY not set for ASR")
        self.client = AsyncGroq(api_key=self.api_key)
        
    async def process_audio(self, audio_bytes: bytes) -> str:
        if not self.client:
            return "Error: No API Key"
            
        try:
            # Create a WAV file in memory
            # The dashboard sends 16kHz, 1 channel, 16-bit PCM (Int16)
            # We need to wrap it in a WAV container for Groq/Whisper
            buffer = io.BytesIO()
            with wave.open(buffer, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2) # 16-bit = 2 bytes
                wav_file.setframerate(16000)
                wav_file.writeframes(audio_bytes)
                
            buffer.seek(0)
            
            # Send to Groq Whisper
            # Adding a prompt to help Groq with context
            transcription = await self.client.audio.transcriptions.create(
                file=("audio.wav", buffer.read()),
                model="whisper-large-v3",
                response_format="json",
                language="en",
                temperature=0.0,
                prompt="The speaker is talking to a customer service agent named Emma. They might be asking about services, limitations, or general help."
            )
            text = transcription.text.strip()
            
            # Filter common Whisper hallucinations on silence/static
            hallucinations = [
                "Thank you.", "Thank you", "Thanks for watching", 
                "Bye-bye", "Bye bye", "Bye.", "Subtitle", 
                "Transcribed by", "www.", "Please subscribe"
            ]
            if any(h.lower() in text.lower() for h in hallucinations) and len(text) < 20:
                print(f"Hallucination detected: '{text}' - ignoring")
                return None
                
            return text
            
        except Exception as e:
            print(f"ASR Error: {e}")
            return ""
