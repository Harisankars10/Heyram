"""
Groq API Client Helper

Lightweight OpenAI-compatible HTTP client for live AI inference via Groq,
with strict JSON extraction and image/PDF preprocessing helpers.
"""

import base64
import io
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)


class GroqAIClient:
    """Client wrapper for Groq OpenAI-compatible chat and vision completions."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        text_model: Optional[str] = None,
        vision_model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ):
        self.api_key = (api_key if api_key is not None else settings.effective_ai_api_key).strip()
        self.base_url = (base_url or settings.effective_groq_base_url).rstrip("/")
        self.text_model = text_model or settings.GROQ_TEXT_MODEL
        self.vision_model = vision_model or settings.GROQ_VISION_MODEL
        self.timeout_seconds = timeout_seconds or settings.GROQ_TIMEOUT_SECONDS

    def ensure_configured(self) -> None:
        """Fail closed when live AI mode is enabled without an API key."""
        if not self.api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GROQ_API_KEY or AI_SERVICE_API_KEY must be configured when USE_MOCK_AI=False",
            )

    @staticmethod
    def _parse_json_content(raw_content: str) -> Dict[str, Any]:
        """Parse JSON object from model message content, handling code fences safely."""
        cleaned = (raw_content or "").strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned)

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="AI provider returned invalid JSON response",
                )
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"AI provider returned malformed JSON: {exc}",
                ) from exc

        if not isinstance(parsed, dict):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="AI provider JSON response must be an object",
            )
        return parsed

    def chat_json(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        max_tokens: int = 1500,
        temperature: float = 0.1,
    ) -> Tuple[Dict[str, Any], int]:
        """Execute a Groq JSON-mode completion and return (parsed_json, elapsed_ms)."""
        self.ensure_configured()
        chosen_model = model or self.text_model
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": chosen_model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        started = time.perf_counter()
        max_attempts = 3
        response = None
        for attempt in range(1, max_attempts + 1):
            try:
                response = httpx.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout_seconds,
                )
            except httpx.HTTPError as exc:
                logger.error("Groq API transport error (%s): %s", chosen_model, exc)
                if attempt == max_attempts:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Unable to reach Groq AI service",
                    ) from exc
                time.sleep(attempt)
                continue
            # Retry rate limits and transient upstream errors with bounded backoff.
            if response.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                try:
                    wait = float(response.headers.get("retry-after", attempt * 2))
                except ValueError:
                    wait = attempt * 2
                wait = min(max(wait, 0.5), 10.0)
                logger.warning("Groq API HTTP %s (%s); retrying in %.1fs", response.status_code, chosen_model, wait)
                time.sleep(wait)
                continue
            break

        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        if response.status_code >= 400:
            logger.error("Groq API HTTP %s (%s): %s", response.status_code, chosen_model, response.text[:300])
            if response.status_code == 429:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="AI service is rate limited; please retry shortly",
                    headers={"Retry-After": response.headers.get("retry-after", "10")},
                )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Groq AI service error ({response.status_code})",
            )

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            logger.error("Unexpected Groq payload structure: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unexpected response structure from Groq AI service",
            ) from exc

        return self._parse_json_content(content), elapsed_ms

    def vision_json(
        self,
        prompt_text: str,
        image_data_urls: List[str],
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 1500,
    ) -> Tuple[Dict[str, Any], int]:
        """Execute a Groq multimodal Vision + JSON completion over up to 5 images."""
        # Images first, then the instruction text: reduces the model anchoring on listing
        # text before it has looked at the photos.
        content_parts: List[Dict[str, Any]] = [
            {"type": "image_url", "image_url": {"url": data_url}} for data_url in image_data_urls[:5]
        ]
        content_parts.append({"type": "text", "text": prompt_text})

        messages: List[Dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": content_parts})

        return self.chat_json(
            messages=messages,
            model=model or self.vision_model,
            max_tokens=max_tokens,
            temperature=0.1,
        )

    @staticmethod
    def bytes_to_data_url(raw_bytes: bytes, filename_hint: Optional[str] = None) -> Optional[str]:
        """Encode supported raster image bytes into a base64 data URI."""
        if not raw_bytes:
            return None

        mime_type: Optional[str] = None
        if raw_bytes.startswith(b"\xff\xd8\xff"):
            mime_type = "image/jpeg"
        elif raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            mime_type = "image/png"
        elif raw_bytes.startswith(b"RIFF") and len(raw_bytes) >= 12 and raw_bytes[8:12] == b"WEBP":
            mime_type = "image/webp"
        elif filename_hint:
            lower = filename_hint.lower()
            if lower.endswith((".jpg", ".jpeg")):
                mime_type = "image/jpeg"
            elif lower.endswith(".png"):
                mime_type = "image/png"
            elif lower.endswith(".webp"):
                mime_type = "image/webp"

        if not mime_type:
            return None

        raw_bytes, mime_type = GroqAIClient._shrink_image(raw_bytes, mime_type)
        encoded = base64.b64encode(raw_bytes).decode("ascii")
        return f"data:{mime_type};base64,{encoded}"

    @staticmethod
    def _shrink_image(raw_bytes: bytes, mime_type: str, max_edge: int = 1280) -> Tuple[bytes, str]:
        """Downscale/re-encode large photos so multi-image vision requests stay well
        under Groq's base64 request limit and per-minute token budget."""
        if len(raw_bytes) <= 350_000:
            return raw_bytes, mime_type
        try:
            from io import BytesIO
            from PIL import Image

            with Image.open(BytesIO(raw_bytes)) as img:
                img = img.convert("RGB")
                img.thumbnail((max_edge, max_edge))
                out = BytesIO()
                img.save(out, format="JPEG", quality=82, optimize=True)
                return out.getvalue(), "image/jpeg"
        except Exception as exc:  # corrupt image etc.: fall back to original bytes
            logger.warning("Image downscale failed, sending original: %s", exc)
            return raw_bytes, mime_type

    @classmethod
    def extract_pdf_content(
        cls,
        pdf_bytes: bytes,
        max_pages: int = 4,
        max_images: int = 3,
    ) -> Tuple[str, List[str]]:
        """Extract text and embedded images from a PDF document safely via pypdf."""
        try:
            from pypdf import PdfReader
        except ImportError:
            logger.warning("pypdf not installed; PDF text/image extraction unavailable")
            return "", []

        text_chunks: List[str] = []
        image_urls: List[str] = []
        try:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            for page in reader.pages[:max_pages]:
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    text_chunks.append(page_text)
                if len(image_urls) < max_images:
                    for image_file in getattr(page, "images", []):
                        if len(image_urls) >= max_images:
                            break
                        url = cls.bytes_to_data_url(image_file.data, getattr(image_file, "name", None))
                        if url:
                            image_urls.append(url)
        except Exception as exc:
            logger.warning("Failed to parse PDF bytes for AI extraction: %s", exc)
            return "", []

        return "\n\n".join(text_chunks).strip(), image_urls

