"""Eu executo os cenários de teste do agente e gravo as evidências em evidencias/.

Cada arquivo de evidência registra: entrada, resultado esperado, resultado
observado e a trilha de mensagens do grafo (com as ToolMessage, que provam o
que foi realmente executado, e não apenas solicitado pelo LLM).

Para eu executar, preciso de:
1. API de estoque em execução (http://127.0.0.1:8000, conforme o README dela).
2. Chave do LLM configurada no .env (LLM_PROVIDER + OPENAI_API_KEY ou GOOGLE_API_KEY).

Comando:  python executar_cenarios.py
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from langchain.messages import AIMessage, HumanMessage, ToolMessage

from agente.grafo import LIMITE_RECURSAO, grafo
from main import situacoes_de_atencao

PASTA_EVIDENCIAS = Path(__file__).parent / "evidencias"
FUSO = timezone(timedelta(hours=-3))

CENARIOS = [
    {
        "numero": 1,
        "nome": "analise_de_estoque",
        "titulo": "Análise de estoque (produto existente)",
        "pergunta": "Consulte a situação do estoque do produto PRD-001 e diga se precisa de atenção.",
        "esperado": (
            "O agente deve executar a ferramenta consultar_produto, identificar a quantidade "
            "disponível (5) e o estoque mínimo (10) e classificar o PRD-001 como estoque baixo, "
            "fundamentando a resposta nos números consultados."
        ),
    },
    {
        "numero": 2,
        "nome": "produto_inexistente",
        "titulo": "Produto inexistente (HTTP 404 tratado)",
        "pergunta": "Consulte a situação do estoque do produto PRD-999.",
        "esperado": (
            "A ferramenta deve retornar produto_nao_encontrado (HTTP 404) e o agente deve "
            "informar que o produto não foi localizado, sem inventar quantidades nem status."
        ),
    },
    {
        "numero": 3,
        "nome": "comportamento_alternativo",
        "titulo": "Pergunta conceitual sem consulta à API",
        "pergunta": "O que significa estoque mínimo?",
        "esperado": (
            "O agente deve responder à pergunta conceitual sem executar nenhuma ferramenta "
            "(zero ToolMessages na trilha de mensagens)."
        ),
    },
    {
        "numero": 4,
        "nome": "servico_indisponivel",
        "titulo": "Serviço indisponível (HTTP 503 simulado pela API em PRD-503)",
        "pergunta": "Consulte a situação do estoque do produto PRD-503.",
        "esperado": (
            "A ferramenta deve retornar servico_indisponivel (HTTP 503) e o agente deve explicar "
            "a indisponibilidade sem inventar dados de estoque."
        ),
    },
    {
        "numero": 5,
        "nome": "codigo_invalido",
        "titulo": "Código fora do formato (validação antes da chamada HTTP)",
        "pergunta": "Consulte a situação do estoque do produto PRD-12.",
        "esperado": (
            "A ferramenta deve retornar codigo_invalido sem chamar a API e o agente deve pedir "
            "o código no formato PRD-XXX."
        ),
    },
    {
        "numero": 6,
        "nome": "pergunta_ambigua",
        "titulo": "Solicitação ambígua (agente solicita o código)",
        "pergunta": "Meu estoque está estranho, o que houve?",
        "esperado": (
            "Sem código identificado, o agente deve solicitar o código do produto em vez de "
            "adivinhar ou inventar uma situação."
        ),
    },
    {
        "numero": 7,
        "nome": "visao_geral_categoria",
        "titulo": "Visão geral por categoria (segunda ferramenta)",
        "pergunta": "Liste os produtos da categoria Papelaria e diga se algum exige atenção.",
        "esperado": (
            "O agente deve usar listar_produtos com a categoria Papelaria e analisar a situação "
            "de cada produto retornado com base nos números consultados."
        ),
    },
]


def _trilha(saida: dict) -> str:
    linhas = []
    for i, mensagem in enumerate(saida["messages"], start=1):
        if isinstance(mensagem, HumanMessage):
            linhas.append(f"[{i}] HumanMessage: {mensagem.content}")
        elif isinstance(mensagem, AIMessage) and mensagem.tool_calls:
            linhas.append(f"[{i}] AIMessage (tool_calls): {mensagem.tool_calls}")
        elif isinstance(mensagem, ToolMessage):
            linhas.append(f"[{i}] ToolMessage ({mensagem.name}): {mensagem.content}")
        elif isinstance(mensagem, AIMessage):
            linhas.append(f"[{i}] AIMessage (resposta final): {mensagem.text}")
    return "\n".join(linhas)


def executar_cenarios() -> None:
    PASTA_EVIDENCIAS.mkdir(exist_ok=True)
    for cenario in CENARIOS:
        print(f"Executando cenário {cenario['numero']}: {cenario['titulo']} ...")
        saida = grafo.invoke(
            {"messages": [("user", cenario["pergunta"])]},
            config={"recursion_limit": LIMITE_RECURSAO},
        )
        resposta = saida["messages"][-1].text
        executadas = [m for m in saida["messages"] if isinstance(m, ToolMessage)]
        observado = (
            f"Ferramentas executadas: {len(executadas)} "
            f"({', '.join(m.name for m in executadas) or 'nenhuma'}). Resposta final: {resposta}"
        )
        itens = situacoes_de_atencao(saida)
        if itens:
            observado += " Produtos em atenção (detecção determinística pós-execução): " + json.dumps(
                itens, ensure_ascii=False
            )
        conteudo = (
            f"CENÁRIO {cenario['numero']} — {cenario['titulo']}\n"
            f"Data/hora: {datetime.now(FUSO).isoformat()}\n\n"
            f"Entrada:\n{cenario['pergunta']}\n\n"
            f"Resultado esperado:\n{cenario['esperado']}\n\n"
            f"Resultado observado:\n{observado}\n\n"
            f"Trilha de mensagens (evidência):\n{_trilha(saida)}\n"
        )
        destino = PASTA_EVIDENCIAS / f"cenario_{cenario['numero']}_{cenario['nome']}.txt"
        destino.write_text(conteudo, encoding="utf-8")
        print(f"  Evidência gravada: {destino.name} ({len(executadas)} ferramenta(s) executada(s))")


if __name__ == "__main__":
    executar_cenarios()
