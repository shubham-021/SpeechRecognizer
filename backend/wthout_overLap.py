from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import json
import speech_recognition as sr
from collections import deque
import time
from audio_utils import calculate_rms
from llm_response import llm_output

app = FastAPI()
r = sr.Recognizer()

# Audio settings
SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2  # 16-bit PCM = 2 bytes
WINDOW_DURATION = 1.0  # seconds
BYTES_PER_SECOND = SAMPLE_RATE * SAMPLE_WIDTH
SILENCE_THRESHOLD = 500  # RMS threshold (tune this!)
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

    transcript_text = ""
    buffer = deque()
    turn = {"user": True}  # True = user's turn, False = LLM's turn
    last_speaking_time = time.time()

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                try:
                    data = json.loads(message["text"])
                    if data.get("type") == "stop":
                        break
                    elif data.get("type") == "ai":
                        turn["user"]=True
                        continue
                except json.JSONDecodeError:
                    await websocket.send_text(json.dumps({
                        "type": "error", "text": "Invalid JSON"
                    }))

            elif "bytes" in message:
                audio_chunk = message["bytes"]

                # Energy check: skip if it's not user's turn
                rms = calculate_rms(audio_chunk, SAMPLE_WIDTH)
                is_speaking = rms > SILENCE_THRESHOLD

                if is_speaking:
                    last_speaking_time = time.time()

                silence_duration = time.time() - last_speaking_time
                if silence_duration > SILENCE_DURATION_THRESHOLD and turn["user"]:
                    print("🤖 Switching turn to LLM (user silent)")
                    turn["user"] = False
                    res = llm_output(transcript_text)
                    transcript_text = ""
                    continue

                if not turn["user"]:
                    continue

                buffer.extend(audio_chunk)

                if len(buffer) >= BYTES_PER_SECOND * WINDOW_DURATION:
                    window_bytes = bytes(buffer)
                    buffer.clear()  # Clear buffer for next chunk

                    audio_data = sr.AudioData(window_bytes, sample_rate=SAMPLE_RATE, sample_width=SAMPLE_WIDTH)
                    try:
                        transcript = r.recognize_google(audio_data)
                        print("🗣️ Transcript:", transcript)

                        transcript_text += transcript + " "
                        data = json.dumps({"type": "transcript", "text": transcript})
                        await websocket.send_text(data)
                    except sr.UnknownValueError:
                        pass
                    except sr.RequestError as e:
                        await websocket.send_text(json.dumps({
                            "type": "error", "text": str(e)
                        }))

    except WebSocketDisconnect:
        print("❌ WebSocket disconnected")
    except Exception as e:
        print(f"Unexpected error: {e}")
