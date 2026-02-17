import json
import asyncio
import audioop
import time
from fastapi import WebSocket, WebSocketDisconnect
from asr import ASRHandler
from llm import LLMHandler
from shared import tts_client

class Orchestrator:
    def __init__(self, websocket: WebSocket, config_manager=None):
        self.websocket = websocket
        self.asr_handler = ASRHandler()
        self.llm_handler = LLMHandler(config_manager)
        
        # VAD Parameters
        # Use env-configurable thresholds with more forgiving defaults so
        # normal speech is detected reliably even on quieter microphones.
        import os
        self.sample_width = 2  # 16-bit
        self.silence_threshold = int(os.getenv("VAD_SILENCE_THRESHOLD", "350"))
        self.silence_duration_ms = int(os.getenv("VAD_SILENCE_DURATION_MS", "800"))  # ms of silence to end utterance
        self.speech_buffer = bytearray()
        self.is_speaking = False
        self.silence_start_time = None
        
        # Task management
        self.processing_task = None
        
    async def process_audio(self, audio_chunk: bytes):
        # Calculate Audio Energy (RMS)
        try:
            rms = audioop.rms(audio_chunk, self.sample_width)
        except Exception:
            rms = 0
            
        # VAD Logic
        if rms > self.silence_threshold:
            if not self.is_speaking:
                print(f"Speech detected (RMS: {rms})")
                self.is_speaking = True
                self.speech_buffer = bytearray()
                
            self.is_speaking = True
            self.silence_start_time = None
            self.speech_buffer.extend(audio_chunk)
            
        else:
            if self.is_speaking:
                self.speech_buffer.extend(audio_chunk)
                
                if self.silence_start_time is None:
                    self.silence_start_time = time.time()
                
                duration_silent = (time.time() - self.silence_start_time) * 1000
                if duration_silent > self.silence_duration_ms:
                    utterance = bytes(self.speech_buffer)
                    self.speech_buffer = bytearray()
                    self.is_speaking = False
                    self.silence_start_time = None
                    
                    # Ignore very short utterances (noise)
                    # 16000Hz * 0.3s * 2 bytes = 9600 bytes
                    if len(utterance) < 9600:
                        print(f"Ignoring short utterance ({len(utterance)} bytes)")
                        return

                    print(f"Silence timeout ({duration_silent:.0f}ms) - Processing Turn ({len(utterance)} bytes)")
                    asyncio.create_task(self.process_turn(utterance))

    async def _safe_send_text(self, data: dict):
        """Safely send JSON to websocket, checking state"""
        try:
            if self.websocket.client_state.name == "CONNECTED":
                await self.websocket.send_text(json.dumps(data))
        except Exception as e:
            print(f"Websocket send_text error: {e}")

    async def _safe_send_bytes(self, data: bytes):
        """Safely send binary to websocket, checking state"""
        try:
            if self.websocket.client_state.name == "CONNECTED":
                await self.websocket.send_bytes(data)
        except Exception as e:
            print(f"Websocket send_bytes error: {e}")

    async def process_turn(self, audio_bytes: bytes):
        try:
            # 1. ASR
            transcript = await self.asr_handler.process_audio(audio_bytes)
            print(f"Transcript: {transcript}")
            
            if not transcript or len(transcript) < 2:
                return

            # Send transcript to UI
            await self._safe_send_text({
                "type": "transcript",
                "text": transcript,
                "is_final": True,
                "role": "user"
            })
            
            # 2. LLM & 3. TTS
            await self.process_llm_and_tts(transcript)
        except Exception as e:
            print(f"Error in process_turn: {e}")
            import traceback
            traceback.print_exc()

    async def process_llm_and_tts(self, text: str):
        try:
            full_response = ""
            current_sentence = ""
            
            # Send initial "thinking" transcript
            await self._safe_send_text({
                "type": "transcript",
                "text": "...",
                "is_final": False,
                "role": "assistant"
            })
            
            async for chunk in self.llm_handler.stream_response(text):
                full_response += chunk
                current_sentence += chunk
                
                # Simple sentence splitting
                if any(punct in chunk for punct in ".!?"):
                    clean_sentence = current_sentence.strip()
                    if clean_sentence and len(clean_sentence) > 1:
                        # Process TTS sequentially for now to maintain order
                        # But we could also background this to speed up LLM display
                        await self.process_tts(clean_sentence)
                        current_sentence = ""
                
                # Update UI transcript
                await self._safe_send_text({
                    "type": "transcript",
                    "text": full_response,
                    "is_final": False,
                    "role": "assistant"
                })
                
            # Process remaining
            if current_sentence.strip():
                 await self.process_tts(current_sentence.strip())
                 
            # Final update
            await self._safe_send_text({
                "type": "transcript",
                "text": full_response,
                "is_final": True,
                "role": "assistant"
            })
        except Exception as e:
            print(f"Error in process_llm_and_tts: {e}")

    async def process_tts(self, text: str):
        import os
        import base64
        
        tts_base = os.getenv("TTS_SERVICE_URL", "http://localhost:5002")
        
        try:
            print(f"[TTS] Requesting: '{text[:40]}...'")
            async with tts_client.stream("POST", f"{tts_base}/stream", json={"text": text}) as response:
                if response.status_code != 200:
                    print(f"[TTS] Error {response.status_code}")
                    return
                
                buffer = ""
                chunk_count = 0
                async for chunk in response.aiter_text():
                    buffer += chunk
                    if "\n" in buffer:
                        lines = buffer.split("\n")
                        for line in lines[:-1]:
                            if line.strip():
                                try:
                                    audio_bytes = base64.b64decode(line)
                                    chunk_count += 1
                                    await self._safe_send_bytes(audio_bytes)
                                except Exception as e:
                                    print(f"[TTS] Send error: {e}")
                                    return
                        buffer = lines[-1]
                
                print(f"[TTS] Streamed {chunk_count} chunks")
                            
        except Exception as e:
            print(f"[TTS] Critical Error: {str(e)}")

    async def handle_message(self, message: dict):
        try:
            if "text" in message:
                data = json.loads(message["text"])
                if data.get("type") == "ping":
                    await self._safe_send_text({
                        "type": "pong",
                        "timestamp": data.get("timestamp")
                    })
            elif "bytes" in message:
                await self.process_audio(message["bytes"])
        except Exception as e:
            print(f"Error in handle_message: {e}")
