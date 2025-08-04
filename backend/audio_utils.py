import numpy as np

def calculate_rms(audio_chunk: bytes, sample_width: int) -> float:
    if sample_width == 2:  # 16-bit PCM
        dtype = np.int16
    elif sample_width == 1:  # 8-bit PCM
        dtype = np.int8
    else:
        raise ValueError("Unsupported sample width")

    audio_array = np.frombuffer(audio_chunk, dtype=dtype)
    rms = np.sqrt(np.mean(audio_array.astype(np.float32) ** 2))
    return rms

import io
from pydub import AudioSegment
import uuid
from collections import deque

def save_buffer_as_mp3(buffer: deque):
    audio_bytes = bytes(buffer)
    filename = f"user_audio_{uuid.uuid4().hex}.mp3"

    audio_segment = AudioSegment(
        data=audio_bytes,
        sample_width=2,     # 16-bit PCM
        frame_rate=16000,
        channels=1
    )

    audio_segment.export(filename, format="mp3")
    print(f"💾 Audio saved as {filename}")
    return filename

def buffer_to_audio_segment(buffer: deque) -> AudioSegment:
    return AudioSegment(
        data=bytes(buffer),
        sample_width=2,
        frame_rate=16000,
        channels=1
    )