"""Pacote do agente de análise de estoque (LangGraph)."""
from pathlib import Path

from dotenv import load_dotenv

# Eu carrego o .env da raiz do projeto antes de qualquer módulo ler variáveis.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
