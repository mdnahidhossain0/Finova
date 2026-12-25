import json
from urllib import error, request

from django.conf import settings


def generate(prompt):
    payload = json.dumps({"model": settings.OLLAMA_MODEL, "prompt": prompt[: settings.OLLAMA_MAX_PROMPT_CHARS], "format": "json", "stream": False, "think": False, "keep_alive": "10m", "options": {"num_predict": settings.OLLAMA_MAX_OUTPUT_TOKENS}}).encode()
    call = request.Request(f"{settings.OLLAMA_BASE_URL}/api/generate", data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with request.urlopen(call, timeout=settings.OLLAMA_TIMEOUT_SECONDS) as response:  # nosec B310 - fixed internal URL
            body = json.loads(response.read(1_000_001))
    except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Local model is unavailable.") from exc
    if not isinstance(body, dict) or not isinstance(body.get("response"), str):
        raise RuntimeError("Local model returned an invalid response.")
    return body["response"]
