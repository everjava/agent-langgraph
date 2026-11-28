"""Notificação opcional ao n8n quando o estoque está baixo ou esgotado.

Eu sigo o padrão do webhook da API de referência da aula: uma única tentativa,
timeout curto e nenhuma exceção propagada — uma falha do n8n nunca afeta a
análise do agente (a resposta continua válida mesmo sem a automação).
"""
import os

import httpx
from pydantic import BaseModel

HABILITADO = os.getenv("N8N_WEBHOOK_ENABLED", "false").strip().lower() in {"1", "true", "yes", "sim"}
WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "http://127.0.0.1:5678/webhook/estoque-baixo")
WEBHOOK_TOKEN = os.getenv("N8N_WEBHOOK_TOKEN", "").strip()

EVENTO = "estoque_baixo"


def _timeout_segundos() -> float:
    bruto = os.getenv("N8N_WEBHOOK_TIMEOUT_SEGUNDOS", "3")
    try:
        limite = float(bruto)
    except ValueError:
        return 3.0
    return max(0.5, min(limite, 10.0))


class Notificacao(BaseModel):
    """Resultado do envio: desabilitada, enviada ou falhou."""

    status: str
    mensagem: str


def notificar_baixo_estoque(produto: dict) -> Notificacao:
    """Eu envio o evento de estoque baixo/esgotado ao Webhook do n8n (1 tentativa)."""
    if not HABILITADO:
        return Notificacao(status="desabilitada", mensagem="Notificação ao n8n desabilitada.")
    evento = {
        "evento": EVENTO,
        "produto": {
            "codigo": produto.get("codigo"),
            "nome": produto.get("nome"),
            "quantidade_atual": produto.get("quantidade_atual"),
            "estoque_minimo": produto.get("estoque_minimo"),
            "situacao": produto.get("situacao", "baixo"),
        },
    }
    cabecalhos = {"X-Aula-Token": WEBHOOK_TOKEN} if WEBHOOK_TOKEN else {}
    try:
        resposta = httpx.post(
            WEBHOOK_URL, json=evento, headers=cabecalhos, timeout=_timeout_segundos()
        )
    except httpx.HTTPError:
        return Notificacao(
            status="falhou",
            mensagem="Falha ao enviar o evento ao n8n; a análise continua válida.",
        )
    if resposta.is_success:
        return Notificacao(status="enviada", mensagem="Evento de estoque baixo enviado ao n8n.")
    return Notificacao(
        status="falhou",
        mensagem="O n8n respondeu com erro; a análise continua válida.",
    )
