from fastapi import WebSocket, WebSocketDisconnect, FastAPI
import json
import speech_recognition as sr

r = sr.Recognizer()
text = ''
app = FastAPI()

@app.websocket("/ws/audio")
async def audio_ws(websocket: WebSocket):
    # ✅ Allow WebSocket only from localhost:5173
    origin = websocket.headers.get("origin")
    print("WebSocket origin:", origin)

    if origin not in ["http://localhost:5173", "http://127.0.0.1:5173"]:
        await websocket.close(code=1008)
        print("❌ Rejected WebSocket from unknown origin")
        return

    await websocket.accept()
    print("🔌 WebSocket connected")

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                try:
                    data = json.loads(message["text"])
                    if data.get("type") == "stop":
                        print("🛑 Received stop command")
                        await websocket.send_text("✅ Stopped")
                        break
                except json.JSONDecodeError:
                    print("⚠️ Invalid JSON")
                    await websocket.send_text("⚠️ Invalid JSON")

            # 🔊 Handle raw PCM audio (16-bit, mono, 16kHz)
            elif "bytes" in message:
                audio_chunk = message["bytes"]
                print(f"🎧 Received {len(audio_chunk)} bytes")

                try:
                    # Convert bytes to AudioData for recognition
                    audio_data = sr.AudioData(audio_chunk, sample_rate=16000, sample_width=2)
                    transcript = r.recognize_google(audio_data)
                    print("🗣️ Transcript:", transcript)

                    global text
                    text += transcript + " "
                    await websocket.send_text(f"📝 {transcript}")
                except sr.UnknownValueError:
                    await websocket.send_text("🤷 Could not understand audio")
                except sr.RequestError as e:
                    await websocket.send_text(f"❌ Speech API error: {e}")

    except WebSocketDisconnect:
        print("❌ WebSocket disconnected")
