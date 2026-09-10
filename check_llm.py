"""Check the configured LLM provider works, before committing to a full run.

    python check_llm.py             # one tiny call against the configured model
    python check_llm.py --models    # list every model the endpoint accepts

Reads llmProvider / llmModel / llmBaseUrl from data_folder/config.yaml and the
matching key from data_folder/secrets.yaml.
"""
import sys
import warnings

import yaml

warnings.filterwarnings("ignore")


def list_models(base_url: str, key: str) -> list:
    """Ask an OpenAI-compatible endpoint what models it serves.

    Providers retire model ids frequently, so guessing one from documentation
    goes stale fast - ask the endpoint directly instead.
    """
    import requests
    r = requests.get(f"{base_url.rstrip('/')}/models",
                     headers={"Authorization": f"Bearer {key}"}, timeout=30)
    r.raise_for_status()
    return sorted(m["id"] for m in r.json().get("data", []))

KEY_FOR = {
    "openai": "openai_api_key",
    "gemini": "gemini_api_key",
    "openai_compatible": "llm_api_key",
    "ollama": None,
}


def main():
    config = yaml.safe_load(open("data_folder/config.yaml", encoding="utf-8"))
    secrets = yaml.safe_load(open("data_folder/secrets.yaml", encoding="utf-8"))

    provider = str(config.get("llmProvider") or "openai").strip().lower()
    model = config.get("llmModel") or None
    base_url = config.get("llmBaseUrl") or None

    if provider not in KEY_FOR:
        print(f"[CONFIG] Unknown llmProvider {provider!r}. Use one of: {', '.join(KEY_FOR)}")
        return

    key_name = KEY_FOR[provider]
    key = secrets.get(key_name) if key_name else None
    if key_name and (not key or str(key).startswith("PUT_YOUR_")):
        print(f"[CONFIG] '{key_name}' is not set in data_folder/secrets.yaml")
        return

    print(f"provider : {provider}")
    print(f"model    : {model or '(provider default)'}")
    if base_url:
        print(f"base url : {base_url}")
    print()

    if "--models" in sys.argv:
        if not base_url:
            print("[INFO] --models only works for openai_compatible endpoints.")
            return
        try:
            names = list_models(base_url, key)
            print(f"{len(names)} models available at this endpoint:")
            for n in names:
                print(f"   {'* ' if n == model else '  '}{n}")
            print("\nSet the one you want as llmModel in data_folder/config.yaml")
        except Exception as e:
            print(f"[FAILED] could not list models: {type(e).__name__}: {str(e)[:200]}")
        return

    from src.gpt import build_chat_model

    try:
        reply = build_chat_model(provider, key, model, base_url=base_url).invoke(
            "Reply with the single word: ok")
        print(f"[WORKING] responded -> {reply.content.strip()!r}")
        usage = getattr(reply, "usage_metadata", None) or {}
        if usage:
            print(f"           tokens used on this call: {usage.get('total_tokens', '?')}")
        print("\nYou're good to run:  python main.py --resume <your.pdf>")
    except Exception as e:
        text = str(e)
        print(f"[FAILED] {type(e).__name__}")
        print(f"  {text[:300]}")
        low = text.lower()
        if "credits" in low or "quota" in low or "billing" in low:
            print("\n  -> Out of credit/quota on this provider. Top it up or switch llmProvider.")
        elif "not found" in low or "404" in low or "does not exist" in low or "decommission" in low:
            print("\n  -> That model id is not served by this endpoint.")
            if base_url:
                try:
                    names = list_models(base_url, key)
                    print("     Available models here:")
                    for n in names:
                        print(f"       {n}")
                    print("\n     Put one of these in llmModel in data_folder/config.yaml")
                except Exception:
                    print("     Run `python check_llm.py --models` to list valid ids.")
        elif "401" in low or "invalid" in low and "key" in low:
            print("\n  -> The API key was rejected. Re-copy it from your provider's dashboard.")
        elif "connect" in low or "refused" in low:
            print("\n  -> Could not reach the endpoint. Check llmBaseUrl (and that Ollama is running).")


if __name__ == "__main__":
    main()
