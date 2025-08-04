from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import json
import speech_recognition as sr
import asyncio
from collections import deque
import audioop  # <-- Used for energy level calculation
import time

app = FastAPI()
r = sr.Recognizer()

# Audio settings
SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2  # 16-bit PCM = 2 bytes
WINDOW_DURATION = 1.0  # seconds
STRIDE_DURATION = 0.5  # seconds
BYTES_PER_SECOND = SAMPLE_RATE * SAMPLE_WIDTH
SILENCE_THRESHOLD = 500  # RMS threshold (tune this!)
SILENCE_DURATION_THRESHOLD = 8.0  # seconds

buffer = deque(maxlen=int(BYTES_PER_SECOND * WINDOW_DURATION))
turn = {"user": True}  # True = user's turn, False = LLM's turn
last_speaking_time = time.time()  # track when user last spoke

@app.websocket("/ws/audio")
async def audio_ws(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin not in ["http://localhost:5173", "http://127.0.0.1:5173"]:
        await websocket.close(code=1008)
        print("❌ Rejected WebSocket from unknown origin")
        return

    await websocket.accept()
    print("🔌 WebSocket connected")

    transcript_text = ""
    stride_timer = 0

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
                rms = audioop.rms(audio_chunk, SAMPLE_WIDTH)
                is_speaking = rms > SILENCE_THRESHOLD

                # If user is speaking, update the timestamp
                if is_speaking:
                    last_speaking_time = time.time()

                # Check if silence has been going on for 8+ seconds
                silence_duration = time.time() - last_speaking_time
                if silence_duration > SILENCE_DURATION_THRESHOLD and turn["user"]:
                    print("🤖 Switching turn to LLM (user silent)")
                    turn["user"] = False
                    continue

                # Only process audio if it's user's turn
                if not turn["user"]:
                    continue

                buffer.extend(audio_chunk)
                stride_timer += len(audio_chunk) / BYTES_PER_SECOND

                if stride_timer >= STRIDE_DURATION:
                    stride_timer = 0
                    if len(buffer) >= BYTES_PER_SECOND * WINDOW_DURATION:
                        window_bytes = bytes(buffer)
                        audio_data = sr.AudioData(window_bytes, sample_rate=SAMPLE_RATE, sample_width=SAMPLE_WIDTH)
                        try:
                            transcript = r.recognize_google(audio_data)
                            print("🗣️ Transcript:", transcript)

                            transcript_text += transcript + " "
                            data = json.dumps({"type": "transcript", "text": transcript})
                            await websocket.send_text(data)
                        except sr.UnknownValueError:
                            continue
                        except sr.RequestError as e:
                            await websocket.send_text(json.dumps({
                                "type": "error", "text": str(e)
                            }))

    except WebSocketDisconnect:
        print("❌ WebSocket disconnected")
