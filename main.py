"""CLI do agente de análise de estoque.

recebe a pergunta, executo o grafo e mostro a resposta final (messages[-1]);
com --trilha, exibe a trilha completa de mensagens como evidência.

Uso:
    python main.py "Qual a situação do estoque do PRD-001?"
    python main.py "Liste os produtos da categoria Papelaria" --trilha
    python main.py               # modo interativo (pergunta por pergunta)
"""
import argparse
import json

from langchain.messages import AIMessage, HumanMessage, ToolMessage

from agente.grafo import LIMITE_RECURSAO, grafo
from notificacao import notificar_baixo_estoque


def classificar_estoque(quantidade_atual: int, estoque_minimo: int) -> str:
    """Regra determinística de classificação (a mesma tabela que eu passo no prompt)."""
    if quantidade_atual == 0:
        return "esgotado"
    if quantidade_atual <= estoque_minimo:
        return "baixo"
    return "normal"


def situacoes_de_atencao(saida: dict) -> list[dict]:
    """Eu leio as ToolMessages realmente executadas e aponto produtos que exigem atenção.

    Eu faço a checagem de forma determinística (fora do LLM), no padrão de
    tratar o erro antes de voltar ao modelo, como visto em aula.
    """
    itens = []
    for mensagem in saida["messages"]:
        if not isinstance(mensagem, ToolMessage):
            continue
        conteudo = mensagem.content
        if isinstance(conteudo, str):
            try:
                conteudo = json.loads(conteudo)
            except ValueError:
                continue
        if isinstance(conteudo, dict) and conteudo.get("ok") and "produto" in conteudo:
            produto = conteudo["produto"]
            situacao = classificar_estoque(
                produto["quantidade_atual"], produto["estoque_minimo"]
            )
            if situacao != "normal":
                itens.append({**produto, "situacao": situacao})
    return itens


def _imprimir_trilha(saida: dict) -> None:
    """ Imprime trilha de execução para acompanhar melhor o fluxo
    """
    print("\n--- trilha de mensagens ---")
    for i, mensagem in enumerate(saida["messages"], start=1):
        if isinstance(mensagem, HumanMessage):
            print(f"[{i}] USUÁRIO: {mensagem.content}")
        elif isinstance(mensagem, AIMessage) and mensagem.tool_calls:
            print(f"[{i}] LLM SOLICITOU TOOL: {mensagem.tool_calls}")
        elif isinstance(mensagem, ToolMessage):
            print(f"[{i}] TOOL EXECUTADA: {mensagem.name} → {mensagem.content}")
        elif isinstance(mensagem, AIMessage):
            print(f"[{i}] RESPOSTA DO AGENTE: {mensagem.text}")
    print("---------------------------\n")


def executar(pergunta: str, mostrar_trilha: bool = False) -> str:
    """Eu executo o grafo e devolvo a resposta final."""
    saida = grafo.invoke(
        {"messages": [("user", pergunta)]},
        config={"recursion_limit": LIMITE_RECURSAO},
    )
    if mostrar_trilha:
        _imprimir_trilha(saida)
    resposta = saida["messages"][-1].text
    print(resposta)
    for produto in situacoes_de_atencao(saida):
        resultado = notificar_baixo_estoque(produto)
        print(f"[n8n] {resultado.mensagem}")
    return resposta


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Agente de análise de estoque (LLM + LangGraph)."
    )
    parser.add_argument(
        "pergunta", nargs="*", help="Pergunta ao agente; se omitida, entra no modo interativo."
    )
    parser.add_argument(
        "--trilha", action="store_true", help="Mostra a trilha de mensagens do grafo."
    )
    argumentos = parser.parse_args()
    if argumentos.pergunta:
        executar(" ".join(argumentos.pergunta), mostrar_trilha=argumentos.trilha)
        return
    while True:
        try:
            pergunta = input("Pergunta (enter vazio para sair): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not pergunta:
            break
        executar(pergunta, mostrar_trilha=argumentos.trilha)


if __name__ == "__main__":
    main()
