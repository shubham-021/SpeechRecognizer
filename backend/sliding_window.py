from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import json
import speech_recognition as sr
import asyncio
from collections import deque

app = FastAPI()
r = sr.Recognizer()

# Audio settings
SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2  # 16-bit PCM = 2 bytes
WINDOW_DURATION = 1.0  # seconds
STRIDE_DURATION = 0.5  # seconds
BYTES_PER_SECOND = SAMPLE_RATE * SAMPLE_WIDTH

# Use deque for efficient sliding window
buffer = deque(maxlen=int(BYTES_PER_SECOND * WINDOW_DURATION))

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
    stride_timer = 0  # to manage overlap timing

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                try:
                    data = json.loads(message["text"])
                    if data.get("type") == "stop":
                        print("🛑 Received stop command")
                        # await websocket.send_text("✅ Stopped")
                        break
                except json.JSONDecodeError:
                    data = json.dumps({"type" : "error" , "text" : "Invalid JSON"})
                    await websocket.send_text(data)

            elif "bytes" in message:
                audio_chunk = message["bytes"]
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
                            data = json.dumps({"type" : "transcript" , "text" : transcript})
                            await websocket.send_text(data)
                        except sr.UnknownValueError:
                            # data = json.dumps({"type" : "error" , "text" : "Could not understand audio" })
                            # print(data)
                            # # await websocket.send_text(data)
                            continue
                        except sr.RequestError as e:
                            data = json.dumps({"type" : "error" , "text" : e})
                            await websocket.send_text(data)

    except WebSocketDisconnect:
        print("❌ WebSocket disconnected")
