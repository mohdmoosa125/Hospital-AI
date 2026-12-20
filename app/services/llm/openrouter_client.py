"""Send only application-defined tags. Never interpolate patient input."""
import os
import time
import httpx
from .model_config import BASE
from .model_router import candidates
from .fallback_handler import local_choice


def choose(topic, options):
    key = os.getenv("OPENROUTER_API_KEY")
    if not key or not BASE.startswith("https://") or topic not in {"joint_navigation", "blood_count"}:
        return local_choice(options)
    try:
        with httpx.Client(base_url=BASE + "/", timeout=3, headers={"Authorization": f"Bearer {key}"}) as client:
            models = candidates(client.get("models").raise_for_status().json()["data"])
            for i, model in enumerate(models + models[:1]):
                if i:
                    time.sleep(.25 * 2 ** (i - 1))
                try:
                    result = client.post("chat/completions", json={
                        "model": model, "temperature": float(os.getenv("OPENROUTER_TEMPERATURE", "0")),
                        "max_tokens": int(os.getenv("OPENROUTER_MAX_TOKENS", "32")),
                        "messages": [{"role": "user", "content":
                            f"Choose the clearest patient wording for {topic}. Reply only 0 or 1. {list(enumerate(options))}"}]
                    })
                    if result.status_code == 429:
                        break
                    answer = result.raise_for_status().json()["choices"][0]["message"]["content"].strip()
                    if answer in ("0", "1"):
                        return options[int(answer)], "openrouter"
                except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, IndexError):
                    continue
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        pass
    return local_choice(options)
