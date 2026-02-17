import httpx
import os

# Persistent HTTP Client for TTS to avoid overhead
# Using a longer timeout to allow for model loading if needed
tts_client = httpx.AsyncClient(timeout=60.0)

async def close_clients():
    await tts_client.aclose()
