"""Grafo do agente (LangGraph) — eu mantenho o grafo em arquivo apartado do código principal.

Topologia, no padrão das aulas:

    START → agente ──(tool_calls)──→ consulta ──→ agente
               └─(sem tool_calls)─────────────→ END

- estado compartilhado: MessagesState (o reducer acumula as mensagens novas);
- transição condicional: eu uso tools_condition ("tools" quando há tool_calls,
  "__end__" quando não há — condição de encerramento natural);
- condição de parada extra: eu passo recursion_limit no config do invoke.
"""
import os

from langchain.messages import SystemMessage
from langgraph.graph import MessagesState, StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from agente.config import modelo
from agente.prompts import INSTRUCOES
from agente.tools import ferramentas

LIMITE_RECURSAO = int(os.getenv("LIMITE_RECURSAO", "12"))

modelo_com_ferramentas = modelo.bind_tools(ferramentas)


def agente_node(state: MessagesState):
    """Nó do LLM: eu deixo o modelo decidir entre responder direto ou pedir uma ferramenta."""
    resposta = modelo_com_ferramentas.invoke(
        [SystemMessage(content=INSTRUCOES)] + state["messages"]
    )
    return {"messages": [resposta]}


def criar_grafo():
    builder = StateGraph(MessagesState)
    builder.add_node("agente", agente_node)
    builder.add_node("consulta", ToolNode(ferramentas))# ferramentas= tools.consultar_produto(), tools.listar_produtos()
    builder.add_edge(START, "agente")
    builder.add_conditional_edges(
        "agente", tools_condition, {"tools": "consulta", "__end__": END}
    )
    builder.add_edge("consulta", "agente")
    return builder.compile()


grafo = criar_grafo()
