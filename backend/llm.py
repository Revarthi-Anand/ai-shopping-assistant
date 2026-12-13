import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

MODELS = [m for m in (os.getenv("GEMINI_MODEL"), os.getenv("GEMINI_FALLBACK_MODEL")) if m]
THINKING = os.getenv("THINKING_LEVEL", "low").lower()   # minimal | low | medium | high

RETRYABLE = (429, 500, 503, 504)
ATTEMPTS_PER_MODEL = 3


def _config(system, json_output, level):
    options = {"system_instruction": system, "temperature": 0.3}
    if json_output:
        options["response_mime_type"] = "application/json"
    if level:
        options["thinking_config"] = types.ThinkingConfig(thinking_level=level)
    return types.GenerateContentConfig(**options)


def ask_llm(prompt, system="You are a helpful assistant.", json_output=False, level=None):
    level = level or THINKING
    last_error = None
    for model in MODELS:
        use_level = level
        for attempt in range(ATTEMPTS_PER_MODEL):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=_config(system, json_output, use_level),
                )
                return response.text
            except APIError as e:
                if e.code == 400 and use_level:
                    use_level = None   # this model may not support the setting, retry without it
                    continue
                if e.code not in RETRYABLE:
                    raise
                last_error = e
                time.sleep(2 ** attempt)
    raise last_error or RuntimeError("No LLM model is configured")