"""Configuração do LLM — mesmo padrão das aulas: init_chat_model + .env.

Eu escolho o provedor pela variável LLM_PROVIDER (openai ou gemini) e posso
personalizar o modelo por OPENAI_MODEL / GEMINI_MODEL. Eu mantenho as chaves
sempre no .env, nunca no código.
"""
import os

from langchain.chat_models import init_chat_model

PROVEDOR = os.getenv("LLM_PROVIDER", "openai").strip().lower()


def _obter_modelo():
    if PROVEDOR in ("1", "openai"):
        modelo_id = f'openai:{os.getenv("OPENAI_MODEL", "gpt-4.1-mini")}'
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("Configure OPENAI_API_KEY no arquivo .env (veja o .env.example).")
    elif PROVEDOR in ("2", "google", "gemini", "google_genai"):
        modelo_id = f'google_genai:{os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")}'
        if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
            raise RuntimeError("Configure GOOGLE_API_KEY no arquivo .env (veja o .env.example).")
    else:
        raise ValueError("LLM_PROVIDER inválido. Use openai ou gemini.")
    # Eu uso temperature=0 para respostas mais previsíveis, como nos exemplos das aulas.
    return init_chat_model(modelo_id, temperature=0)


modelo = _obter_modelo()
