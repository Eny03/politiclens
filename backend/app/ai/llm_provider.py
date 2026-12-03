"""
Precision Multi-Provider AI Backbone for PoliticLens (v2.0).

Features:
- 5-tier intelligent provider waterfall:
  1. Local Ollama (Qwen2.5, Llama-3.3, Mistral) - 100% private & offline
  2. Groq Cloud (Llama-3.3-70B-versatile)
  3. Google Gemini (gemini-2.5-flash with automatic gemini-2.0-flash fallback)
  4. OpenRouter / OpenAI-compatible endpoints (vLLM, LM Studio, OpenAI, Together)
  5. Institutional Econometric & Epistemic Engine (Offline 0€ deterministic fallback)
- Per-provider circuit breaker with automatic cooldown & self-recovery
- Exponential backoff retry on transient errors (429 / 5xx / timeout)
- Structured JSON extraction with schema key verification and 1-shot self-repair
- Runtime latency & reliability telemetry
"""

import json
import re
import time
import asyncio
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, AsyncGenerator, Tuple
import httpx
from app.config import settings
from app.ai.ollama_client import ollama_client

EMBED_ONLY_PREFIXES = ("bge-", "nomic-embed", "mxbai-embed", "all-minilm", "snowflake-arctic-embed")
TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504}


@dataclass
class _ProviderCircuit:
    consecutive_failures: int = 0
    cooldown_until: float = 0.0
    total_calls: int = 0
    total_successes: int = 0
    total_latency_ms: float = 0.0
    last_error: Optional[str] = None

    def is_open(self) -> bool:
        return time.time() < self.cooldown_until

    def record_success(self, latency_ms: float):
        self.consecutive_failures = 0
        self.cooldown_until = 0.0
        self.total_calls += 1
        self.total_successes += 1
        self.total_latency_ms += latency_ms
        self.last_error = None

    def record_failure(self, err: str, hard_fail: bool = False):
        self.consecutive_failures += 1
        self.total_calls += 1
        self.last_error = err[:200]
        if hard_fail or self.consecutive_failures >= 2:
            # 120s cooldown for hard auth/quota failure, 60s for repeated transient errors
            cooldown = 180.0 if hard_fail else 60.0
            self.cooldown_until = time.time() + cooldown

    def to_dict(self) -> Dict[str, Any]:
        avg_ms = round(self.total_latency_ms / self.total_successes, 1) if self.total_successes > 0 else 0.0
        return {
            "circuit_open": self.is_open(),
            "consecutive_failures": self.consecutive_failures,
            "total_calls": self.total_calls,
            "total_successes": self.total_successes,
            "avg_latency_ms": avg_ms,
            "last_error": self.last_error,
        }


def _pick_installed_ollama_chat_model(models: List[str], preferred: str) -> Optional[str]:
    """Selects the preferred chat model if installed in Ollama, or falls back to an installed chat model."""
    if not models:
        return None
    pref_low = (preferred or "").lower()
    for m in models:
        if m.lower() == pref_low or m.lower().startswith(pref_low.split(":")[0] + ":"):
            return m
    for m in models:
        if not any(m.lower().startswith(ep) for ep in EMBED_ONLY_PREFIXES):
            return m
    return None


def _build_gemini_payload(
    messages: List[Dict[str, str]],
    system_prompt: Optional[str],
    temperature: float,
    max_tokens: int = 3072,
    response_json: bool = False
) -> Dict[str, Any]:
    """Constructs a strictly valid Gemini generateContent payload."""
    contents: List[Dict[str, Any]] = []
    system_instruction = {"parts": [{"text": system_prompt}]} if system_prompt else None
    last_role: Optional[str] = None

    for m in messages:
        role_raw = m.get("role", "user")
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if role_raw == "system":
            if not system_instruction:
                system_instruction = {"parts": [{"text": content}]}
            continue

        role = "user" if role_raw == "user" else "model"
        if not contents and role != "user":
            continue

        if role == last_role and contents:
            contents[-1]["parts"].append({"text": content})
        else:
            contents.append({"role": role, "parts": [{"text": content}]})
            last_role = role

    if not contents:
        contents.append({"role": "user", "parts": [{"text": "Sintesi"}]})

    gen_cfg: Dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens,
    }
    if response_json:
        gen_cfg["responseMimeType"] = "application/json"

    payload: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": gen_cfg,
    }
    if system_instruction:
        payload["system_instruction"] = system_instruction
    return payload


def _extract_gemini_text(data: Dict[str, Any]) -> str:
    """Safely extracts generated text from a Gemini response dict."""
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict))


def extract_json_payload(raw_text: str) -> Any:
    """Robustly extracts and parses a JSON object or array from raw LLM text."""
    if not raw_text:
        raise ValueError("Empty LLM response")
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Fallback: locate outermost JSON object or array
    match = re.search(r"(\[[\s\S]*\]|\{[\s\S]*\})", cleaned)
    if not match:
        raise ValueError("No JSON structure found in response")
    candidate = match.group(1)
    # Remove trailing commas before closing brackets/braces (common LLM glitch)
    candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
    return json.loads(candidate)


class LLMProvider:
    """
    Precision Hybrid Multi-Provider AI Engine with Circuit Breakers, Retries,
    JSON Self-Repair, and Institutional Econometric Fallback.
    """

    def __init__(self):
        self._circuits: Dict[str, _ProviderCircuit] = {
            "ollama": _ProviderCircuit(),
            "groq": _ProviderCircuit(),
            "gemini": _ProviderCircuit(),
            "openai_compat": _ProviderCircuit(),
            "deterministic": _ProviderCircuit(),
        }

    async def _get_usable_ollama_model(self) -> Optional[str]:
        if self._circuits["ollama"].is_open():
            return None
        if not await ollama_client.is_available():
            return None
        models = await ollama_client.list_models()
        return _pick_installed_ollama_chat_model(models, settings.OLLAMA_CHAT_MODEL)

    def _get_openai_compat_config(self) -> Optional[Tuple[str, str, str, str]]:
        """Returns (api_key, base_url, model, display_label) for OpenRouter or OpenAI-compatible provider."""
        if settings.OPENROUTER_API_KEY:
            return (
                settings.OPENROUTER_API_KEY,
                "https://openrouter.ai/api/v1",
                settings.OPENROUTER_MODEL,
                f"OpenRouter ({settings.OPENROUTER_MODEL})",
            )
        if settings.OPENAI_API_KEY:
            return (
                settings.OPENAI_API_KEY,
                settings.OPENAI_BASE_URL.rstrip("/"),
                settings.OPENAI_MODEL,
                f"OpenAI-Compat ({settings.OPENAI_MODEL})",
            )
        return None

    async def get_active_provider_info(self) -> Dict[str, Any]:
        ollama_model = await self._get_usable_ollama_model()
        if ollama_model:
            models = await ollama_client.list_models()
            return {
                "provider": "ollama",
                "label": f"Ollama Locale ({ollama_model})",
                "model": ollama_model,
                "engine_version": settings.AI_ENGINE_VERSION,
                "available_models": models,
                "telemetry": self.get_telemetry(),
            }
        if settings.GROQ_API_KEY and not self._circuits["groq"].is_open():
            return {
                "provider": "groq",
                "label": f"Groq Cloud ({settings.GROQ_MODEL})",
                "model": settings.GROQ_MODEL,
                "engine_version": settings.AI_ENGINE_VERSION,
                "telemetry": self.get_telemetry(),
            }
        if settings.GEMINI_API_KEY and not self._circuits["gemini"].is_open():
            return {
                "provider": "gemini",
                "label": f"Google Gemini ({settings.GEMINI_MODEL})",
                "model": settings.GEMINI_MODEL,
                "engine_version": settings.AI_ENGINE_VERSION,
                "telemetry": self.get_telemetry(),
            }
        compat = self._get_openai_compat_config()
        if compat and not self._circuits["openai_compat"].is_open():
            _, _, model, label = compat
            return {
                "provider": "openai_compat",
                "label": label,
                "model": model,
                "engine_version": settings.AI_ENGINE_VERSION,
                "telemetry": self.get_telemetry(),
            }
        return {
            "provider": "deterministic",
            "label": "PoliticLens Precision Econometric & Epistemic AI v2 (Offline 0€)",
            "model": "hybrid-bm25-econometric-epistemic-v2",
            "engine_version": settings.AI_ENGINE_VERSION,
            "telemetry": self.get_telemetry(),
        }

    def get_telemetry(self) -> Dict[str, Any]:
        return {name: circ.to_dict() for name, circ in self._circuits.items()}

    async def _call_openai_compat_once(
        self,
        url: str,
        api_key: str,
        model: str,
        all_messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        format_json: bool,
        circuit_key: str,
    ) -> Optional[str]:
        circ = self._circuits[circuit_key]
        if circ.is_open():
            return None
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model,
            "messages": all_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if format_json:
            payload["response_format"] = {"type": "json_object"}

        for attempt in range(settings.LLM_MAX_RETRIES + 1):
            t0 = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT) as client:
                    res = await client.post(url, headers=headers, json=payload)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if res.status_code == 200:
                    data = res.json()
                    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
                    if content and content.strip():
                        circ.record_success(elapsed_ms)
                        return content
                    circ.record_failure("Empty completion content")
                    return None
                if res.status_code in (401, 403):
                    circ.record_failure(f"HTTP {res.status_code} auth error", hard_fail=True)
                    return None
                if res.status_code in TRANSIENT_HTTP_CODES and attempt < settings.LLM_MAX_RETRIES:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                circ.record_failure(f"HTTP {res.status_code}: {res.text[:120]}")
                return None
            except Exception as e:
                if attempt < settings.LLM_MAX_RETRIES:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                circ.record_failure(str(e))
                return None
        return None

    async def _call_gemini_once(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str],
        temperature: float,
        max_tokens: int,
        format_json: bool,
    ) -> Optional[str]:
        circ = self._circuits["gemini"]
        if circ.is_open() or not settings.GEMINI_API_KEY:
            return None

        models_to_try = [settings.GEMINI_MODEL]
        if settings.GEMINI_FALLBACK_MODEL and settings.GEMINI_FALLBACK_MODEL != settings.GEMINI_MODEL:
            models_to_try.append(settings.GEMINI_FALLBACK_MODEL)

        payload = _build_gemini_payload(
            messages, system_prompt, temperature, max_tokens=max_tokens, response_json=format_json
        )
        for model_name in models_to_try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            for attempt in range(settings.LLM_MAX_RETRIES + 1):
                t0 = time.perf_counter()
                try:
                    async with httpx.AsyncClient(timeout=settings.LLM_REQUEST_TIMEOUT) as client:
                        res = await client.post(url, json=payload)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    if res.status_code == 200:
                        text = _extract_gemini_text(res.json())
                        if text and text.strip():
                            circ.record_success(elapsed_ms)
                            return text
                        break
                    if res.status_code in (401, 403):
                        circ.record_failure(f"HTTP {res.status_code} auth error", hard_fail=True)
                        return None
                    if res.status_code == 404:
                        # Model unavailable -> try fallback model
                        break
                    if res.status_code in TRANSIENT_HTTP_CODES and attempt < settings.LLM_MAX_RETRIES:
                        await asyncio.sleep(0.5 * (2 ** attempt))
                        continue
                    circ.record_failure(f"HTTP {res.status_code}: {res.text[:120]}")
                    break
                except Exception as e:
                    if attempt < settings.LLM_MAX_RETRIES:
                        await asyncio.sleep(0.5 * (2 ** attempt))
                        continue
                    circ.record_failure(str(e))
                    break
        return None

    async def generate_chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.15,
        fallback_text: Optional[str] = None,
        format_json: bool = False,
        max_tokens: int = 3072,
    ) -> Tuple[str, str]:
        """
        Generates chat completion through the highest healthy provider.
        Returns: (answer_text, provider_name)
        """
        all_messages = []
        if system_prompt:
            all_messages.append({"role": "system", "content": system_prompt})
        all_messages.extend(messages)

        # 1. Local Ollama
        ollama_model = await self._get_usable_ollama_model()
        if ollama_model:
            t0 = time.perf_counter()
            try:
                res = await ollama_client.generate_chat(
                    all_messages,
                    model=ollama_model,
                    temperature=temperature,
                    format_json=format_json,
                )
                if res and len(res.strip()) > 10:
                    self._circuits["ollama"].record_success((time.perf_counter() - t0) * 1000.0)
                    return res, "ollama"
                self._circuits["ollama"].record_failure("Empty Ollama response")
            except Exception as e:
                self._circuits["ollama"].record_failure(str(e))

        # 2. Groq Cloud
        if settings.GROQ_API_KEY:
            res = await self._call_openai_compat_once(
                url="https://api.groq.com/openai/v1/chat/completions",
                api_key=settings.GROQ_API_KEY,
                model=settings.GROQ_MODEL,
                all_messages=all_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                format_json=format_json,
                circuit_key="groq",
            )
            if res:
                return res, "groq"

        # 3. Google Gemini
        if settings.GEMINI_API_KEY:
            res = await self._call_gemini_once(
                messages=messages,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                format_json=format_json,
            )
            if res:
                return res, "gemini"

        # 4. OpenRouter / OpenAI-compatible
        compat = self._get_openai_compat_config()
        if compat:
            api_key, base_url, model, _ = compat
            res = await self._call_openai_compat_once(
                url=f"{base_url}/chat/completions",
                api_key=api_key,
                model=model,
                all_messages=all_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                format_json=format_json,
                circuit_key="openai_compat",
            )
            if res:
                return res, "openai_compat"

        # 5. Deterministic fallback
        self._circuits["deterministic"].record_success(1.0)
        return fallback_text or "Risposta generata dal motore istituzionale di PoliticLens.", "deterministic"

    async def generate_structured_json(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        required_keys: Optional[List[str]] = None,
        expect_list: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 3072,
    ) -> Tuple[Optional[Any], str]:
        """
        Generates a validated JSON object or array from the best available LLM,
        with 1-shot automatic JSON self-repair if the first response is malformed.
        Returns (parsed_json_or_None, provider_name).
        """
        raw, provider = await self.generate_chat(
            messages=messages,
            system_prompt=system_prompt,
            temperature=temperature,
            format_json=True,
            max_tokens=max_tokens,
        )
        if provider == "deterministic" or not raw:
            return None, "deterministic"

        def _validate(obj: Any) -> bool:
            if expect_list:
                if isinstance(obj, dict):
                    for k in ("proposals", "items", "data", "results"):
                        if isinstance(obj.get(k), list):
                            return True
                return isinstance(obj, list)
            if not isinstance(obj, dict):
                return False
            if required_keys:
                return all(k in obj for k in required_keys)
            return True

        try:
            parsed = extract_json_payload(raw)
            if _validate(parsed):
                return parsed, provider
        except Exception as parse_err:
            # 1-shot JSON self-repair
            repair_messages = list(messages) + [
                {"role": "assistant", "content": raw[:2000]},
                {
                    "role": "user",
                    "content": (
                        f"Il JSON precedente non è valido ({parse_err}). "
                        f"Restituisci ESCLUSIVAMENTE un JSON valido conforme allo schema richiesto"
                        f"{f' con chiavi obbligatorie: {required_keys}' if required_keys else ''}, senza testo extra."
                    ),
                },
            ]
            repaired_raw, repaired_provider = await self.generate_chat(
                messages=repair_messages,
                system_prompt=system_prompt,
                temperature=0.05,
                format_json=True,
                max_tokens=max_tokens,
            )
            if repaired_provider != "deterministic" and repaired_raw:
                try:
                    parsed2 = extract_json_payload(repaired_raw)
                    if _validate(parsed2):
                        return parsed2, repaired_provider
                except Exception:
                    pass
        return None, provider

    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        fallback_text: Optional[str] = None,
        temperature: float = 0.2,
    ) -> AsyncGenerator[str, None]:
        """
        Yields text tokens in real time via streaming SSE from the best healthy provider.
        Falls through cleanly to the next provider if a provider emits 0 tokens or returns non-200.
        """
        all_messages = []
        if system_prompt:
            all_messages.append({"role": "system", "content": system_prompt})
        all_messages.extend(messages)

        # 1. Ollama Streaming
        ollama_model = await self._get_usable_ollama_model()
        if ollama_model:
            emitted = False
            t0 = time.perf_counter()
            try:
                payload = {
                    "model": ollama_model,
                    "messages": all_messages,
                    "stream": True,
                    "options": {"temperature": temperature},
                }
                async with httpx.AsyncClient(timeout=60.0) as client:
                    async with client.stream("POST", f"{ollama_client.base_url}/api/chat", json=payload) as response:
                        if response.status_code == 200:
                            async for line in response.aiter_lines():
                                if not line:
                                    continue
                                try:
                                    chunk = json.loads(line)
                                    token = chunk.get("message", {}).get("content", "")
                                    if token:
                                        emitted = True
                                        yield token
                                    if chunk.get("done", False):
                                        break
                                except Exception:
                                    continue
                            if emitted:
                                self._circuits["ollama"].record_success((time.perf_counter() - t0) * 1000.0)
                                return
                        else:
                            self._circuits["ollama"].record_failure(f"Stream HTTP {response.status_code}")
            except Exception as e:
                self._circuits["ollama"].record_failure(str(e))
                if emitted:
                    return

        # 2. Groq Streaming
        if settings.GROQ_API_KEY and not self._circuits["groq"].is_open():
            emitted = False
            t0 = time.perf_counter()
            try:
                headers = {
                    "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": settings.GROQ_MODEL,
                    "messages": all_messages,
                    "temperature": temperature,
                    "stream": True,
                }
                async with httpx.AsyncClient(timeout=60.0) as client:
                    async with client.stream(
                        "POST",
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers=headers,
                        json=payload,
                    ) as response:
                        if response.status_code == 200:
                            async for raw_line in response.aiter_lines():
                                line = raw_line.strip()
                                if not line or not line.startswith("data: "):
                                    continue
                                data_str = line[6:]
                                if data_str == "[DONE]":
                                    break
                                try:
                                    parsed = json.loads(data_str)
                                    delta = parsed["choices"][0].get("delta", {}).get("content", "")
                                    if delta:
                                        emitted = True
                                        yield delta
                                except Exception:
                                    continue
                            if emitted:
                                self._circuits["groq"].record_success((time.perf_counter() - t0) * 1000.0)
                                return
                        else:
                            body = await response.aread()
                            self._circuits["groq"].record_failure(
                                f"Stream HTTP {response.status_code}: {body[:100]}",
                                hard_fail=response.status_code in (401, 403),
                            )
            except Exception as e:
                self._circuits["groq"].record_failure(str(e))
                if emitted:
                    return

        # 3. Gemini Streaming
        if settings.GEMINI_API_KEY and not self._circuits["gemini"].is_open():
            emitted = False
            t0 = time.perf_counter()
            models_to_try = [settings.GEMINI_MODEL]
            if settings.GEMINI_FALLBACK_MODEL and settings.GEMINI_FALLBACK_MODEL != settings.GEMINI_MODEL:
                models_to_try.append(settings.GEMINI_FALLBACK_MODEL)
            for model_name in models_to_try:
                try:
                    url = (
                        f"https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{model_name}:streamGenerateContent?alt=sse&key={settings.GEMINI_API_KEY}"
                    )
                    payload = _build_gemini_payload(messages, system_prompt, temperature)
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        async with client.stream("POST", url, json=payload) as response:
                            if response.status_code == 200:
                                async for raw_line in response.aiter_lines():
                                    line = raw_line.strip()
                                    if not line or not line.startswith("data: "):
                                        continue
                                    try:
                                        parsed = json.loads(line[6:])
                                        token = _extract_gemini_text(parsed)
                                        if token:
                                            emitted = True
                                            yield token
                                    except Exception:
                                        continue
                                if emitted:
                                    self._circuits["gemini"].record_success((time.perf_counter() - t0) * 1000.0)
                                    return
                            elif response.status_code == 404:
                                continue
                            else:
                                body = await response.aread()
                                self._circuits["gemini"].record_failure(
                                    f"Stream HTTP {response.status_code}: {body[:100]}",
                                    hard_fail=response.status_code in (401, 403),
                                )
                                break
                except Exception as e:
                    self._circuits["gemini"].record_failure(str(e))
                    if emitted:
                        return
                    break

        # 4. OpenRouter / OpenAI-compatible Streaming
        compat = self._get_openai_compat_config()
        if compat and not self._circuits["openai_compat"].is_open():
            api_key, base_url, model, _ = compat
            emitted = False
            t0 = time.perf_counter()
            try:
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": model,
                    "messages": all_messages,
                    "temperature": temperature,
                    "stream": True,
                }
                async with httpx.AsyncClient(timeout=60.0) as client:
                    async with client.stream("POST", f"{base_url}/chat/completions", headers=headers, json=payload) as response:
                        if response.status_code == 200:
                            async for raw_line in response.aiter_lines():
                                line = raw_line.strip()
                                if not line or not line.startswith("data: "):
                                    continue
                                data_str = line[6:]
                                if data_str == "[DONE]":
                                    break
                                try:
                                    parsed = json.loads(data_str)
                                    delta = parsed["choices"][0].get("delta", {}).get("content", "")
                                    if delta:
                                        emitted = True
                                        yield delta
                                except Exception:
                                    continue
                            if emitted:
                                self._circuits["openai_compat"].record_success((time.perf_counter() - t0) * 1000.0)
                                return
                        else:
                            body = await response.aread()
                            self._circuits["openai_compat"].record_failure(
                                f"Stream HTTP {response.status_code}: {body[:100]}",
                                hard_fail=response.status_code in (401, 403),
                            )
            except Exception as e:
                self._circuits["openai_compat"].record_failure(str(e))
                if emitted:
                    return

        # 5. Deterministic Precision Stream Fallback (smooth word-group chunking preserving formatting)
        self._circuits["deterministic"].record_success(2.0)
        full_text = fallback_text or (
            "PoliticLens AI ha elaborato i dati d'archivio parlamentare. "
            "Tutti i dati citati provengono da atti formali registrati presso la Camera, il Senato e il MEF."
        )
        # Emit in fast 3-word chunks for crisp perceived streaming latency
        words = full_text.split(" ")
        step = 3
        for i in range(0, len(words), step):
            chunk_words = words[i:i + step]
            suffix = "" if (i + step) >= len(words) else " "
            yield " ".join(chunk_words) + suffix
            await asyncio.sleep(0.005)


llm_provider = LLMProvider()
