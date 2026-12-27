"""Explicit opt-in provider adapters. Calls transmit only the prompt supplied by the caller."""
import os
import httpx

class ProviderNotConfigured(RuntimeError): pass

class Provider:
    name = "base"
    async def generate(self, prompt: str, *, system: str = "") -> str:
        raise NotImplementedError

class OpenAIProvider(Provider):
    name = "openai"
    async def generate(self, prompt, *, system=""):
        key = os.getenv("OPENAI_API_KEY")
        if not key: raise ProviderNotConfigured("OPENAI_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=45) as c:
            r = await c.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model":"gpt-4o-mini","messages":[{"role":"system","content":system},{"role":"user","content":prompt}]})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]

class AnthropicProvider(Provider):
    name = "anthropic"
    async def generate(self, prompt, *, system=""):
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key: raise ProviderNotConfigured("ANTHROPIC_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=45) as c:
            r = await c.post("https://api.anthropic.com/v1/messages",
                headers={"x-api-key":key,"anthropic-version":"2023-06-01"},
                json={"model":"claude-3-5-haiku-latest","max_tokens":2048,"system":system,"messages":[{"role":"user","content":prompt}]})
            r.raise_for_status()
            return "".join(x.get("text","") for x in r.json().get("content",[]))

class GeminiProvider(Provider):
    name = "gemini"
    async def generate(self, prompt, *, system=""):
        key = os.getenv("GEMINI_API_KEY")
        if not key: raise ProviderNotConfigured("GEMINI_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=45) as c:
            r = await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={key}",
                json={"systemInstruction":{"parts":[{"text":system}]},"contents":[{"parts":[{"text":prompt}]}]})
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]

def get_provider(name: str) -> Provider:
    providers = {"openai":OpenAIProvider,"anthropic":AnthropicProvider,"gemini":GeminiProvider}
    if name not in providers: raise ValueError("Unsupported provider")
    return providers[name]()
