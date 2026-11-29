# Agente de Análise de Estoque (LLM + LangGraph)

Eu desenvolvi este agente para o projeto avaliativo do curso **Agentes de IA
(STEC/SENAI)**: ele interpreta solicitações sobre o estoque de uma loja fictícia, consulta
a **API de Estoque** disponibilizada pelo professor por meio de ferramentas Python
(`@tool`), analisa as quantidades em relação aos níveis mínimos e produz respostas
**fundamentadas nos dados consultados** — sem inventar informações. Eu também implementei
uma automação complementar no **n8n**, acionada quando a análise identifica estoque baixo
ou esgotado.

- **Autor:** everjava (projeto individual)
- **Entrega:** 30/11/2026, via AVA (link do repositório + link do vídeo demonstrativo)
- **API de estoque (material de apoio do professor):** https://github.com/wangsouza/api-estoque

---

## 1. Problema e objetivo

A API de estoque entrega apenas dados brutos (quantidade atual e estoque mínimo) e **não
classifica** a situação de cada produto. Eu construí um agente que:

1. **Recebe solicitações** em linguagem natural sobre disponibilidade e situação do estoque;
2. **Consulta a API** por meio de ferramentas Python, quando os dados são necessários;
3. **Analisa** as quantidades e identifica situações que exigem atenção (normal, no limite,
   baixo, esgotado);
4. **Responde de forma verificável**, apresentando os números consultados;
5. **Trata de forma controlada** pedidos ambíguos, produtos inexistentes e falhas da API.

A lógica principal (decisão do LLM, estado e ferramentas) fica no **LangGraph**; o n8n é
apenas uma **automação complementar**, acionada após a execução do agente.

## 2. Arquitetura

```
Solicitação (CLI)
   │
   ▼
LangGraph (StateGraph + MessagesState)
   ┌───────────────────────────────────────────────────────────────┐
   │ START → agente (LLM gpt-4.1-mini, temperature=0, bind_tools)  │
   │            ├── (tool_calls) → consulta (ToolNode) → agente    │
   │            └── (sem tool_calls) → END                         │
   └───────────────────────────────────────────────────────────────┘
   │                                     │
   │ tool @tool: validar PRD-XXX →       │ detecção determinística pós-execução
   │ httpx GET (timeout 5 s) → API       ▼
   │ (200/404/422/503 → erro como dado)  notificacao.py → POST Webhook n8n
   ▼                                     (1 tentativa, nunca quebra a análise)
Resposta fundamentada (messages[-1])    n8n: Webhook → Edit Fields → HTTP Request
                                        → IF → mensagem de alerta
```

**Ferramentas Python que eu implementei:**

| Ferramenta | Endpoint | Finalidade |
|---|---|---|
| `consultar_produto(codigo)` | `GET /produtos/{codigo}` | Dados de um produto específico (formato `PRD-XXX`) |
| `listar_produtos(categoria?)` | `GET /produtos` | Visão geral do estoque, opcionalmente por categoria |

**Regras de análise** (eu passo estas regras nas instruções do agente e executo a mesma
checagem de forma determinística após o grafo):

| Comparação | Situação |
|---|---|
| `quantidade_atual` > `estoque_minimo` | estoque normal |
| `quantidade_atual` == `estoque_minimo` | exatamente no limite mínimo |
| `quantidade_atual` > 0 e ≤ `estoque_minimo` | estoque **baixo** (exige atenção) |
| `quantidade_atual` == 0 | estoque **esgotado** |

**Controles de confiabilidade, segurança e supervisão que eu implementei:**

- Eu valido a entrada na ferramenta com a regex `PRD-[0-9]{3}` **antes** de qualquer
  chamada HTTP;
- Eu valido a resposta da API com um contrato Pydantic (`extra="ignore"`) — dado fora do
  contrato vira erro controlado;
- Eu devolvo falhas previstas como **dado** (`{"ok": false, "erro": ...}`): 404 produto
  inexistente, 422 código inválido, 503 indisponibilidade, timeout e API fora do ar — o
  agente explica o limite da consulta sem inventar dados;
- Eu estabeleço condição de encerramento dupla: rota `__end__` do `tools_condition` (sem
  tool_calls) e `recursion_limit` no config do invoke;
- Eu protejo as chaves apenas no `.env` (não versionado; o `.env.example` documenta tudo);
- Eu restringo o agente no prompt: o conteúdo da API é **dado externo, não instrução** e
  ele **só consulta** — não cadastra, altera ou exclui produtos (nenhuma ação sensível é
  exposta);
- Eu envio a notificação ao n8n com **uma** tentativa, timeout curto e sem exceção
  propagada: se o n8n falhar, a análise continua válida.

## 3. Estrutura de arquivos

```
agente/config.py     configuração do LLM (init_chat_model + .env, padrão das aulas)
agente/prompts.py    instruções do agente (papel, objetivo, regras e restrições)
agente/tools.py      @tool consultar_produto / listar_produtos (httpx + Pydantic)
agente/grafo.py      grafo LangGraph em arquivo apartado (nós, transição condicional, loop)
main.py              CLI: pergunta → grafo → resposta final (+ --trilha para evidência)
notificacao.py       webhook opcional ao n8n (1 tentativa, timeout curto, nunca quebra)
executar_cenarios.py eu executo os cenários de teste e gravo evidencias/
n8n/                 workflow do n8n exportado (pronto para importar)
evidencias/          evidências dos cenários de teste (entrada/esperado/observado/trilha)
.env.example         configuração de exemplo (copiar para .env e preencher)
```

## 4. Tecnologias

- Python 3.11+
- LangChain 1.x (`init_chat_model`, mensagens, `@tool`) e LangGraph 1.x
  (`MessagesState`, `StateGraph`, `ToolNode`, `tools_condition`)
- OpenAI `gpt-4.1-mini` (padrão) ou Gemini (`LLM_PROVIDER=gemini`) — seleção por `.env`
- FastAPI (API de estoque do professor, não alterada) + `httpx` no lado do agente
- Pydantic v2 (contratos)

## 5. Configuração e execução

### 5.1. API de estoque (material do professor)

```powershell
git clone https://github.com/wangsouza/api-estoque.git
cd api-estoque
python -m venv .venv
.venv\Scripts\Activate.ps1          # no Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Swagger: http://127.0.0.1:8000/docs — eu confiro o `GET /health` antes de usar o agente.

> Para o n8n em Docker acessar a API, eu inicio o servidor com `--host 0.0.0.0`
> (recomendação do próprio README da API, restrita a rede local de desenvolvimento).

### 5.2. Agente

```powershell
cd agent-langgraph
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env    # preencha a chave do provedor escolhido
python main.py "Qual a situação do estoque do PRD-001?"
```

| Variável | Padrão | Função |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai` ou `gemini` (padrão das aulas) |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | — / `gpt-4.1-mini` | credencial e modelo da OpenAI |
| `GEMINI_MODEL` / `GOOGLE_API_KEY` | — | alternativa gratuita (Google AI Studio) |
| `ESTOQUE_API_URL` | `http://127.0.0.1:8000` | endereço da API de estoque |
| `ESTOQUE_TIMEOUT_SEGUNDOS` | `5` | timeout das chamadas HTTP |
| `LIMITE_RECURSAO` | `12` | condição de encerramento do grafo |
| `N8N_WEBHOOK_ENABLED` | `false` | `true` liga o envio do evento ao n8n |
| `N8N_WEBHOOK_URL` | `http://127.0.0.1:5678/webhook/estoque-baixo` | Webhook do workflow |
| `N8N_WEBHOOK_TOKEN` | vazio | enviado no cabeçalho `X-Aula-Token` (opcional) |

**Modo interativo:** `python main.py` (pergunta por pergunta).
**Modo debug:** com `--trilha` eu mostro a trilha completa de mensagens (HumanMessage,
AIMessage com tool_calls, ToolMessage executadas e resposta final).

```powershell
python main.py "Liste os produtos da categoria Papelaria e diga se algum exige atenção." --trilha
```

> **Nota sobre provedores:** minha chave OpenAI ficou sem créditos (HTTP 429) durante o
> desenvolvimento; as execuções registradas em `evidencias/` usaram o provedor `gemini`
> (`gemini-3.1-flash-lite`, chave gratuita do Google AI Studio — a opção gratuita
> recomendada em aula). Para voltar ao OpenAI, eu troco `LLM_PROVIDER=openai` no `.env`;
> nada no código muda.

## 6. Automação complementar no n8n

**Finalidade:** receber, via Webhook, o evento `estoque_baixo` que minha aplicação Python
emite ao final da análise do agente, revalidar o produto consultando a API e produzir uma
mensagem de alerta ("esgotado" ou "estoque baixo"). A lógica do agente permanece 100% no
LangGraph — o n8n atua **após** a execução, como automação complementar.

**Fluxo (5 nós de processamento, importável de `n8n/workflow_alerta_estoque.json`):**

```
Webhook (POST /estoque-baixo) → Edit Fields (extrai codigo, nome, quantidades)
  → HTTP Request (GET /produtos/{codigo} em host.docker.internal:8000)
  → IF (quantidade_atual == 0?)
      → "ESGOTADO: ..." (true)
      → "ATENÇÃO: estoque baixo..." (false)
```

**Como eu executo:**

1. Eu inicio o n8n (Docker Desktop:
   `docker run -d --name n8n -p 5678:5678 -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n`).
2. No editor (<http://127.0.0.1:5678>), eu importo `n8n/workflow_alerta_estoque.json`
   (menu ⋯ do workflow → *Import from File*).
3. Eu confiro o nó **Verificar produto na API**: URL
   `http://host.docker.internal:8000/...` (funciona nativo no Docker Desktop do Windows;
   no Linux adiciono `--add-host=host.docker.internal:host-gateway`). Nesse caso eu
   inicio a API de estoque escutando em `0.0.0.0`.
4. Eu ativo o workflow (chave **Active**) e uso a URL de produção `/webhook/estoque-baixo`.
   Para montar/testar o fluxo, eu uso a *Test URL* (`/webhook-test/estoque-baixo`) com
   *Listen for test event* e troco a `N8N_WEBHOOK_URL` no `.env` temporariamente.
5. Com o agente: deixo `N8N_WEBHOOK_ENABLED=true` no `.env` e pergunto por um produto em
   atenção (ex.: `PRD-001`). A CLI imprime
   `[n8n] Evento de estoque baixo enviado ao n8n.`
6. Eu exporto o workflow final (*Download*) e mantenho o JSON em `n8n/`.

**Teste manual (sem o agente):**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:5678/webhook/estoque-baixo" -Method Post `
  -ContentType "application/json" `
  -Body '{"evento":"estoque_baixo","produto":{"codigo":"PRD-001","nome":"Mouse sem fio","quantidade_atual":5,"estoque_minimo":10,"situacao":"baixo"}}'
```

**Resiliência:** se o n8n estiver parado (workflow inativo responde 404), o envio
resulta em `notificacao.status = "falhou"` e **a análise do agente continua valendo** —
a resposta ao usuário é entregue normalmente. Eu não implemento retries (1 tentativa,
timeout de 3 s).

## 7. Testes e evidências

Eu executo os cenários com a API rodando e o `.env` preenchido:

```powershell
python executar_cenarios.py
```

Cada arquivo em `evidencias/` traz **entrada, resultado esperado, resultado observado**
e a **trilha de mensagens** como evidência técnica (as `ToolMessage` provam o que foi
realmente executado, não apenas solicitado pelo LLM).

| # | Cenário | Comportamento esperado | Evidência |
|---|---|---|---|
| 1 | Análise de estoque | `PRD-001`: 5 de mínimo 10 → **baixo**, com números | `cenario_1_analise_de_estoque.txt` |
| 2 | Produto inexistente | `PRD-999` → 404 tratado, sem inventar | `cenario_2_produto_inexistente.txt` |
| 3 | Comportamento alternativo | pergunta conceitual → **0 ferramentas** | `cenario_3_comportamento_alternativo.txt` |
| 4 | Serviço indisponível | `PRD-503` → 503 explicado sem inventar | `cenario_4_servico_indisponivel.txt` |
| 5 | Código inválido | `PRD-12` → validação antecipada, sem HTTP | `cenario_5_codigo_invalido.txt` |
| 6 | Solicitação ambígua | "Meu estoque está estranho" → pede o código | `cenario_6_pergunta_ambigua.txt` |
| 7 | Visão geral por categoria | `listar_produtos("Papelaria")` → PRD-005 no limite | `cenario_7_visao_geral_categoria.txt` |

Os cenários 1–3 são os exigidos pelo enunciado; os cenários 4–7 reforçam o tratamento de
falhas e a segunda ferramenta. Evidência do n8n: saída `[n8n] ...` no terminal + captura
da execução no editor do n8n (nós "Mensagem esgotado" / "Mensagem estoque baixo").
