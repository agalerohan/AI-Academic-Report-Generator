import json
import re
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import SystemConfig

settings = get_settings()


class LLMService:
    """
    Multi-provider LLM client (Gemini, OpenAI, OpenAI-compatible/Ollama).
    Never exposes API keys to clients. Gracefully reports unavailable external LLM
    so callers can fall back to deterministic project-grounded synthesis.
    """

    def __init__(self, db: Optional[Session] = None):
        self.provider = settings.LLM_PROVIDER
        self.gemini_api_key = settings.GEMINI_API_KEY
        self.gemini_model = settings.GEMINI_MODEL
        self.openai_api_key = settings.OPENAI_API_KEY
        self.openai_model = settings.OPENAI_MODEL
        self.custom_base_url = settings.LLM_BASE_URL
        self.custom_api_key = settings.LLM_API_KEY
        self.custom_model = settings.LLM_MODEL

        if db is not None:
            cfg = db.query(SystemConfig).filter(SystemConfig.key == "ai_config").first()
            if cfg and isinstance(cfg.value_json, dict):
                v = cfg.value_json
                self.provider = v.get("provider") or self.provider
                self.gemini_model = v.get("gemini_model") or self.gemini_model
                self.openai_model = v.get("openai_model") or self.openai_model
                self.custom_base_url = v.get("custom_base_url") or self.custom_base_url
                self.custom_model = v.get("custom_model") or self.custom_model
                if v.get("gemini_api_key"):
                    self.gemini_api_key = v["gemini_api_key"]
                if v.get("openai_api_key"):
                    self.openai_api_key = v["openai_api_key"]
                if v.get("custom_api_key"):
                    self.custom_api_key = v["custom_api_key"]

    def active_provider(self) -> str:
        if self.provider == "deterministic":
            return "deterministic"
        if self.provider == "gemini" and self.gemini_api_key:
            return "gemini"
        if self.provider == "openai" and self.openai_api_key:
            return "openai"
        if self.provider == "openai_compatible" and self.custom_base_url:
            return "openai_compatible"
        if self.provider == "auto":
            if self.gemini_api_key:
                return "gemini"
            if self.openai_api_key:
                return "openai"
            if self.custom_base_url:
                return "openai_compatible"
        return "deterministic"

    def is_live_llm_available(self) -> bool:
        return self.active_provider() != "deterministic"

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 2400,
    ) -> Optional[str]:
        prov = self.active_provider()
        if prov == "deterministic":
            return None
        try:
            if prov == "gemini":
                return self._call_gemini(system_prompt, user_prompt, temperature, max_tokens)
            if prov == "openai":
                return self._call_openai_compat(
                    "https://api.openai.com/v1",
                    self.openai_api_key,
                    self.openai_model,
                    system_prompt,
                    user_prompt,
                    temperature,
                    max_tokens,
                )
            if prov == "openai_compatible":
                return self._call_openai_compat(
                    self.custom_base_url.rstrip("/"),
                    self.custom_api_key,
                    self.custom_model or "gpt-4o-mini",
                    system_prompt,
                    user_prompt,
                    temperature,
                    max_tokens,
                )
        except Exception:
            return None
        return None

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 2400,
    ) -> Optional[dict[str, Any]]:
        raw = self.generate_text(
            system_prompt + "\nReturn ONLY valid JSON with no markdown fences or commentary.",
            user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if not raw:
            return None
        cleaned = raw.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, dict) else None
        except Exception:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group(0))
                    return data if isinstance(data, dict) else None
                except Exception:
                    return None
        return None

    def _call_gemini(self, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> Optional[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(url, params={"key": self.gemini_api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts).strip() or None

    def _call_openai_compat(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> Optional[str]:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices") or []
            if not choices:
                return None
            return (choices[0].get("message", {}).get("content") or "").strip() or None
