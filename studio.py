import os
import re
import time
from google import genai

# Models tried in order if an earlier one fails or hits a quota/rate limit
FREE_TIER_MODELS = [
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
]


def read_file(path: str, default: str = "") -> str:
    if not os.path.exists(path):
        print(f"[Info] '{path}' not found; using default content.")
        return default
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_file(path: str, content: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def extract_html(text: str) -> str:
    match = re.search(r"```html\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip() + "\n"
    match = re.search(r"```\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip() + "\n"
    return text.strip() + "\n"


def format_error(err: Exception) -> str:
    msg = str(err).strip() or err.__class__.__name__
    lower = msg.lower()
    if "429" in lower or "resource_exhausted" in lower or "quota" in lower:
        return f"Rate/quota limit hit ({msg})"
    if "401" in lower or "403" in lower or "api_key" in lower or "permission" in lower:
        return f"API key or permission issue ({msg})"
    if "404" in lower or "not_found" in lower:
        return f"Model unavailable or not found ({msg})"
    return f"{err.__class__.__name__}: {msg}"


def generate_with_fallback(client: genai.Client, prompt: str, step_name: str) -> tuple[str, str]:
    """Try each model in FREE_TIER_MODELS until one succeeds."""
    errors: list[str] = []

    for index, model_id in enumerate(FREE_TIER_MODELS):
        print(f"[{step_name}] Trying model '{model_id}'...")
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=prompt,
            )
            text = (response.text or "").strip()
            if not text:
                reason = f"[{step_name}] Model '{model_id}' returned an empty response."
                print(f"[Warning] {reason}")
                errors.append(reason)
            else:
                print(f"[{step_name}] Success using '{model_id}'.")
                return text, model_id
        except Exception as exc:
            formatted = format_error(exc)
            print(f"[Error] {step_name} failed on '{model_id}': {formatted}")
            errors.append(f"{model_id} -> {formatted}")

        if index < len(FREE_TIER_MODELS) - 1:
            time.sleep(5)

    summary = "\n  - ".join(errors)
    raise RuntimeError(f"[{step_name}] All models failed:\n  - {summary}")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "[Config Error] GEMINI_API_KEY is missing or empty. "
            "Add it in GitHub: Settings > Secrets and variables > Actions."
        )

    client = genai.Client(api_key=api_key)

    bible = read_file(
        "GAME_BIBLE.md",
        "Magic-based semi-open world game where drawn strokes shape spells.",
    )
    game_html = read_file("index.html")
    if not game_html.strip():
        raise RuntimeError("[File Error] index.html is missing or empty in the repository root.")

    # 1. Director step
    director_prompt = f"""
You are the Director Agent for a magic-based semi-open world game where players draw spells
and small drawing traits (speed, corners, size, stroke length, position) change the spell.

Rulebook:
{bible}

Current index.html length: {len(game_html)} characters.
Pick ONE small, concrete improvement for this cycle (for example: corner sharpness changing spell behavior,
interactive world shrines/trees that react to spells, or new semi-open world zones).
Keep it safe, self-contained in index.html, and under 150 words.
"""
    task, director_model = generate_with_fallback(client, director_prompt, "Director")
    print(f"[Director ({director_model})] Task: {task}")

    time.sleep(15)  # Pause to respect free-tier per-minute rate limits

    # 2. Builder step
    builder_prompt = f"""
You are the Builder Agent. Update index.html to implement this single task:
{task}

Follow this Rulebook strictly:
{bible}

Return ONLY the complete updated index.html inside a single ```html code block. Do not drop existing controls.

Current index.html:
{game_html}
"""
    raw_builder_output, builder_model = generate_with_fallback(client, builder_prompt, "Builder")
    updated_html = extract_html(raw_builder_output)

    # Basic sanity check before overwriting
    has_canvas = "<canvas" in updated_html.lower()
    has_loop = "requestanimationframe" in updated_html.lower()
    big_enough = len(updated_html) > 500

    if has_canvas and has_loop and big_enough:
        write_file("index.html", updated_html)
        print(f"[Success] Updated index.html using '{builder_model}' ({len(updated_html)} chars).")
    else:
        raise RuntimeError(
            f"[Validation Error] Builder output from '{builder_model}' failed sanity check "
            f"(canvas={has_canvas}, loop={has_loop}, length={len(updated_html)}). "
            "Leaving existing index.html untouched."
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[Fatal] {exc}")
        raise
