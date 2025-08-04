from openai import OpenAI
import os
from dotenv import load_dotenv

load_dotenv()


def call_llm(filename):
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    audio_file = open(filename, "rb")

    stream = client.audio.transcriptions.create(
    model="gpt-4o-mini-transcribe", 
    file=audio_file, 
    response_format="text",
    stream=True
    )

    for event in stream:
        yield event