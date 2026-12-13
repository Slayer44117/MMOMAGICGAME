import os
import re
import time
from google import genai

MODEL_ID = "gemini-3.8-flash"


def read_file(path: str, default: str = "") -> str:
    if not os.path.exists(path):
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


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")

    client = genai.Client(api_key=api_key)

    bible = read_file("GAME_BIBLE.md", "Magic-based semi-open world game where drawn strokes shape spells.")
    game_html = read_file("index.html")

    # 1. Director robot picks one small magic/world improvement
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
    director_resp = client.models.generate_content(
        model=MODEL_ID,
        contents=director_prompt,
    )
    task = (director_resp.text or "").strip()
    print("Director task:", task)

    time.sleep(12)  # Pause to respect free-tier per-minute limits

    # 2. Builder robot updates index.html with the single task
    builder_prompt = f"""
You are the Builder Agent. Update index.html to implement this single task:
{task}

Follow this Rulebook strictly:
{bible}

Return ONLY the complete updated index.html inside a single ```html code block. Do not drop existing controls.

Current index.html:
{game_html}
"""
    builder_resp = client.models.generate_content(
        model=MODEL_ID,
        contents=builder_prompt,
    )
    updated_html = extract_html(builder_resp.text or "")

    # Basic sanity check before overwriting
    if "<canvas" in updated_html and "requestAnimationFrame" in updated_html and len(updated_html) > 500:
        write_file("index.html", updated_html)
        print("Updated index.html successfully.")
    else:
        print("Skipped update: generated HTML failed basic sanity check.")


if __name__ == "__main__":
    main()
