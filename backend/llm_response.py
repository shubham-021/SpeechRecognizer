from openai import OpenAI
import os
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

PROMPT = """
    You are a helpful AI agent which helps people based on their given query.
    User is giving his query as an audio input which is being converted to text by developers , so be
    careful while analying the query provided to you.

    Query will be only in english.
    If you find query unrecognizable , ask user to provide query again in a clear manner.
    There is no need to generate any response if query is some gibberish or out of context

    If user's query does not make any sense , you can also try to pick up any key word from the query and answer it.
    Example : 
        User's Query : hi I am Java
        Response : are you referring to the brand Java or the computer language Java , can you please clarify.
"""

messages = [
    {"role" : "system" , "content" : PROMPT}
]

def llm_output(input : str):
    messages.append({"role" : "user" , "content" : input})
    response = client.chat.completions.create(
        model="gpt-4",
        messages=messages,
        stream=True
    )

    for chunk in response:
        print(chunk)

    # return True