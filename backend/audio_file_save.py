from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import json
from collections import deque
import time
from audio_utils import calculate_rms
from audio_utils import save_buffer_as_mp3
from audio_to_text_llm import call_llm
import os
from openai.types.audio import TranscriptionTextDeltaEvent , TranscriptionTextDoneEvent
import webrtcvad
from llm_response import llm_output

vad = webrtcvad.Vad()
vad.set_mode(3)
app = FastAPI()

# Audio settings
SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2  # 16-bit PCM = 2 bytes
WINDOW_DURATION = 1.0  # seconds
BYTES_PER_SECOND = SAMPLE_RATE * SAMPLE_WIDTH
SILENCE_THRESHOLD = 5000  # RMS threshold (tune this!)
SILENCE_DURATION_THRESHOLD = 8.0  # seconds


@app.websocket("/ws/audio")
async def audio_ws(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin not in ["http://localhost:5173", "http://127.0.0.1:5173"]:
        await websocket.close(code=1008)
        print("❌ Rejected WebSocket from unknown origin")
        return

    await websocket.accept()
    print("🔌 WebSocket connected")

    buffer = deque()
    last_speaking_time = time.time()
    i = 0
    was_silent = False

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                try:
                    data = json.loads(message["text"])
                    if data.get("type") == "stop":
                        break
                except json.JSONDecodeError:
                    await websocket.send_text(json.dumps({
                        "type": "error", "text": "Invalid JSON"
                    }))

            elif "bytes" in message:
                audio_chunk = message["bytes"]

                # Energy check: skip if it's not user's turn
                rms = calculate_rms(audio_chunk, SAMPLE_WIDTH)
                # if(rms>SILENCE_THRESHOLD):
                #     print(rms)
                is_speaking = vad.is_speech(audio_chunk, SAMPLE_RATE) and rms > SILENCE_THRESHOLD

                if is_speaking:
                    buffer.extend(audio_chunk)
                    print(f"Listening...{i}")
                    i += 1
                    last_speaking_time = time.time()

                silence_duration = time.time() - last_speaking_time
                is_silent = silence_duration > SILENCE_DURATION_THRESHOLD
                if is_silent and not was_silent:
                    print("Silence detected")
                    filename = save_buffer_as_mp3(buffer)
                    buffer.clear()
                    for chunk in call_llm(filename):
                        if isinstance(chunk , TranscriptionTextDeltaEvent):
                            print(chunk.delta)
                        if isinstance(chunk , TranscriptionTextDoneEvent):
                            llm_output(chunk.text)
                    
                    if os.path.exists(filename):
                        os.remove(filename)
                        print(f"{filename} deleted.")
                    else:
                        print(f"{filename} does not exist.")

                was_silent = is_silent

    except WebSocketDisconnect:
        print("❌ WebSocket disconnected")
    except Exception as e:
        print(f"Unexpected error: {e}")
