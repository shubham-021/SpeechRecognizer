from fastapi import WebSocket, WebSocketDisconnect, FastAPI
import json
import speech_recognition as sr

r = sr.Recognizer()
app = FastAPI()

@app.websocket("/ws/audio")
async def audio_ws(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin not in ["http://localhost:5173", "http://127.0.0.1:5173"]:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    print("🔌 WebSocket connected")

    audio_chunks = bytearray()  # ✅ buffer

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                try:
                    data = json.loads(message["text"])
                    if data.get("type") == "stop":
                        print("🛑 Received stop command")

                        if audio_chunks:
                            try:
                                audio_data = sr.AudioData(bytes(audio_chunks), sample_rate=16000, sample_width=2)
                                transcript = r.recognize_google(audio_data)
                                print("🗣️ Transcript:", transcript)
                                await websocket.send_text(f"📝 {transcript}")
                            except sr.UnknownValueError:
                                await websocket.send_text("🤷 Could not understand audio")
                            except sr.RequestError as e:
                                await websocket.send_text(f"❌ Speech API error: {e}")
                        else:
                            await websocket.send_text("⚠️ No audio to transcribe")

                        break
                except json.JSONDecodeError:
                    await websocket.send_text("⚠️ Invalid JSON")

            elif "bytes" in message:
                audio_chunk = message["bytes"]
                print(f"🎧 Received {len(audio_chunk)} bytes")
                audio_chunks.extend(audio_chunk)  # ✅ append to buffer

    except WebSocketDisconnect:
        print("❌ WebSocket disconnected")
