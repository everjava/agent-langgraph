"""Ferramentas que consultam a API de estoque do professor por HTTP.

Eu aplico, nos padrões das aulas:
- validar o código ANTES de gastar uma chamada HTTP (validação antecipada);
- validar a resposta da API com um contrato Pydantic (extra="ignore");
- devolver falhas previstas como DADO ({"ok": False, "erro": ...}), nunca
  como exceção — assim o agente consegue explicar o limite da consulta.
"""
import os
import re

import httpx
from langchain.tools import tool
from pydantic import BaseModel, ConfigDict, Field, ValidationError

BASE_URL = os.getenv("ESTOQUE_API_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = float(os.getenv("ESTOQUE_TIMEOUT_SEGUNDOS", "5"))
CODIGO_REGEX = r"PRD-[0-9]{3}"


class Produto(BaseModel):
    """Contrato público de um produto retornado pela API de estoque."""

    model_config = ConfigDict(extra="ignore")

    codigo: str = Field(pattern=r"^PRD-[0-9]{3}$")
    nome: str
    categoria: str
    quantidade_atual: int = Field(ge=0)
    estoque_minimo: int = Field(ge=0)
    unidade: str


def validar_codigo(codigo: str) -> str:
    """Eu normalizo ('prd-001' → 'PRD-001') e valido o formato PRD-XXX antes de chamar a API."""
    codigo = codigo.strip().upper()
    if not re.fullmatch(CODIGO_REGEX, codigo):
        raise ValueError("Código inválido; use o formato PRD-XXX (exemplo: PRD-001).")
    return codigo


def _erro(codigo: str, erro: str) -> dict:
    if codigo:
        return {"ok": False, "codigo": codigo, "erro": erro}
    return {"ok": False, "erro": erro}


def consultar_produto_http(codigo: str) -> dict:
    """Eu consulto um produto na API (GET /produtos/{codigo}); falhas previstas viram dados."""
    try:
        codigo = validar_codigo(codigo)
    except ValueError:
        return _erro(codigo, "codigo_invalido")

    try:
        resposta = httpx.get(f"{BASE_URL}/produtos/{codigo}", timeout=TIMEOUT)
        if resposta.status_code == 404:
            return _erro(codigo, "produto_nao_encontrado")
        if resposta.status_code == 422:
            return _erro(codigo, "codigo_invalido")
        if resposta.status_code >= 500:
            return _erro(codigo, "servico_indisponivel")
        resposta.raise_for_status()
        produto = Produto.model_validate(resposta.json())
        return {"ok": True, "produto": produto.model_dump(mode="json")}
    except httpx.TimeoutException:
        return _erro(codigo, "tempo_esgotado")
    except httpx.RequestError:
        return _erro(codigo, "api_fora_do_ar")
    except (ValueError, ValidationError):  # JSON incorreto ou contrato incompatível
        return _erro(codigo, "resposta_invalida")
    except httpx.HTTPStatusError:
        return _erro(codigo, "falha_http")


def listar_produtos_http(categoria: str | None = None) -> dict:
    """Eu listo produtos na API (GET /produtos), opcionalmente por categoria."""
    params = {"categoria": categoria.strip()} if categoria and categoria.strip() else None
    try:
        resposta = httpx.get(f"{BASE_URL}/produtos", params=params, timeout=TIMEOUT)
        if resposta.status_code >= 500:
            return _erro("", "servico_indisponivel")
        resposta.raise_for_status()
        dados = resposta.json()
        produtos = [Produto.model_validate(item).model_dump(mode="json") for item in dados.get("produtos", [])]
        return {"ok": True, "total": len(produtos), "produtos": produtos}
    except httpx.TimeoutException:
        return _erro("", "tempo_esgotado")
    except httpx.RequestError:
        return _erro("", "api_fora_do_ar")
    except (ValueError, ValidationError):
        return _erro("", "resposta_invalida")
    except httpx.HTTPStatusError:
        return _erro("", "falha_http")


@tool
def consultar_produto(codigo: str) -> dict:
    """Consulta um produto da loja fictícia pelo código, no formato PRD-XXX (exemplo: PRD-001).

    Devolve codigo, nome, categoria, quantidade_atual, estoque_minimo e unidade.
    Use quando o usuário pedir a situação, a quantidade ou o estoque de um produto específico.
    """
    return consultar_produto_http(codigo)


@tool
def listar_produtos(categoria: str | None = None) -> dict:
    """Lista os produtos da loja fictícia com quantidade atual e estoque mínimo.

    O parâmetro categoria é opcional; sem ele, lista todos os produtos.
    Use quando o usuário pedir uma visão geral do estoque ou perguntar por uma categoria.
    """
    return listar_produtos_http(categoria)


ferramentas = [consultar_produto, listar_produtos]
