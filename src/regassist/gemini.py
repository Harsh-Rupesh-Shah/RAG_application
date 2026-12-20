"""The two Gemini calls (embed, generate), with waiting on rate limits."""

import json
import re
import time

import httpx2
from google import genai
from google.genai import errors, types

DIMENSIONS = 768
RETRY_CODES = {429, 500, 502, 503, 504}


class DailyQuotaExhausted(Exception):
    pass


def make_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=90_000))  # ms


def with_retry(call, attempts: int = 8):
    for attempt in range(attempts):
        try:
            return call()
        except httpx2.TransportError as error:  # no reply at all: a dropped connection or a timeout
            if attempt == attempts - 1:
                raise
            delay = min(60, 5 * 2**attempt)
            print(f"  No reply from Gemini ({error}), waiting {delay}s", flush=True)
            time.sleep(delay)
        except errors.APIError as error:
            if error.code not in RETRY_CODES:
                raise
            details = json.dumps(error.details, default=str)
            if error.code == 429 and "PerDay" in details:
                raise DailyQuotaExhausted(error.message) from error
            if attempt == attempts - 1:
                raise
            # Google usually says how long to wait; otherwise back off exponentially
            told = re.search(r'"retryDelay": "([\d.]+)s"', details)
            delay = float(told[1]) + 1 if told else min(60, 5 * 2**attempt)
            print(f"  Gemini returned {error.code}, waiting {delay:.0f}s", flush=True)
            time.sleep(delay)


def embed(client: genai.Client, model: str, texts: list[str]) -> list[list[float]]:
    # gemini-embedding-2 merges a plain list of strings into ONE vector,
    # so every text needs its own Content object
    contents = [types.Content(parts=[types.Part.from_text(text=text)]) for text in texts]
    config = types.EmbedContentConfig(output_dimensionality=DIMENSIONS)
    response = with_retry(lambda: client.models.embed_content(model=model, contents=contents, config=config))
    vectors = [embedding.values for embedding in response.embeddings]
    if len(vectors) != len(texts):
        raise RuntimeError(f"Asked for {len(texts)} embeddings, got {len(vectors)}")
    return vectors


def query_text(question: str) -> str:
    # query format that gemini-embedding-2 expects, matching the document format in chunk.py
    return f"task: question answering | query: {question}"


def embed_query(client: genai.Client, model: str, question: str) -> list[float]:
    return embed(client, model, [query_text(question)])[0]


def generate(client: genai.Client, model: str, system: str, prompt: str, schema=None):
    """Returns the response and how long the successful call took, without retry waits."""
    config = types.GenerateContentConfig(system_instruction=system)
    if schema:  # force JSON that matches a pydantic model
        config.response_mime_type = "application/json"
        config.response_schema = schema

    def call():
        started = time.monotonic()
        response = client.models.generate_content(model=model, contents=prompt, config=config)
        return response, time.monotonic() - started

    return with_retry(call)
