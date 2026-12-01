"""Optional xAI Grok Vision scene analysis for captured search-and-rescue images."""
import base64
from pathlib import Path

import requests


class GrokError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


SYSTEM_PROMPT = (
    "You are an AI assistant supporting Search and Rescue (SAR) operators. "
    "Analyze the provided image concisely in 4 short bullet points:\n"
    "1. Person posture & visibility (e.g., standing, seated, lying, partially occluded, clothing colors)\n"
    "2. Environment & terrain (e.g., water, debris, forest, urban, indoor)\n"
    "3. Visible hazards or obstacles for responders\n"
    "4. Rescue triage note (always state that human operator verification is required).\n"
    "Describe only what is clearly visible; never invent details or coordinates."
)


def analyze_image(image_path: Path, api_key: str, model: str = "grok-2-vision-1212", context: str = "") -> str:
    if not api_key:
        raise GrokError("XAI_API_KEY is not configured in .env", status_code=503)
    if not image_path.is_file():
        raise GrokError("Detection image file not found on disk", status_code=404)

    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    user_text = "Analyze this search-and-rescue detection frame."
    if context:
        user_text += f" Detection context: {context}"

    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 350,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    {"type": "text", "text": user_text},
                ],
            },
        ],
    }

    try:
        r = requests.post(
            "https://api.x.ai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
    except requests.RequestException as e:
        raise GrokError(f"Unable to reach xAI API: {e.__class__.__name__}", status_code=502) from e

    if r.status_code >= 400:
        try:
            err = r.json().get("error") or r.json().get("message") or r.text[:250]
        except ValueError:
            err = r.text[:250]
        raise GrokError(f"xAI API error ({r.status_code}): {err}", status_code=502)

    data = r.json()
    choices = data.get("choices") or []
    text = choices[0].get("message", {}).get("content", "").strip() if choices else ""
    if not text:
        raise GrokError("xAI API returned an empty analysis", status_code=502)
    return text
