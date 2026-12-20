# Residencial Aurora: assistente virtual com Google ADK

API em Python (FastAPI) com um assistente construído em Google ADK 2.2.0. O morador reserva o salão de festas, a churrasqueira e a quadra, cancela as próprias reservas, autoriza visitantes e tira dúvidas sobre o regulamento. As regras críticas estão no código e continuam valendo qualquer que seja a mensagem.

> O modelo decide o caminho, o código decide o que é permitido.

## Arquitetura

```
POST /sessoes/{id}/mensagens ──► aurora (principal) ──transfer──► reservas     ──► tools de reservas  ──► SQLite (aurora.db)
POST /sessoes/{id}/confirmacoes        só roteia        │───────► visitantes   ──► tools de visitantes ──► SQLite (aurora.db)
                                                        └───────► regulamento  ──► consultar_regulamento ──► dados/regulamento.md
sessões e eventos do ADK ──► SQLite (sessions.db)
```

| Agente | Responsabilidade | Como é acionado | Por quê |
| --- | --- | --- | --- |
| `aurora` (`aurora/agentes.py`) | Agente principal. Só roteia o pedido para o especialista certo. Sem tools e sem regulamento nas instruções | É a raiz do `App`; recebe cada mensagem do `Runner` | Mantém o contexto do principal pequeno e barato, e deixa as regras fora dele |
| `reservas` | Reservar, cancelar e listar reservas; checar se a data está livre | `sub_agents` do principal, por `transfer_to_agent` | Concentra as tools de reserva, que são as únicas que podem gerar cobrança |
| `visitantes` | Autorizar visitantes e listar as autorizações do morador | `sub_agents` do principal | Autorizar libera acesso ao prédio, uma regra de confirmação diferente da cobrança |
| `regulamento` | Responder dúvidas consultando o regulamento | `sub_agents` do principal | É o único com a tool `consultar_regulamento`; o texto fica fora do histórico das outras conversas |

**Por que `sub_agents` e não `AgentTool`.** Testei as duas topologias no ADK 2.2.0 com SQLite: com `AgentTool` o pedido de confirmação não chega aos eventos da sessão principal, e a API não consegue listá-lo nem retomá-lo. Com `sub_agents` a confirmação aparece nos eventos e a resposta retoma a tool certa, inclusive depois de reiniciar a API (decisão AD-001 em `.specs/STATE.md`).

**Armazenamento.** Dois arquivos SQLite em `.data/` (ignorado pelo Git): `aurora.db` guarda reservas, visitantes e o contador de códigos, e `sessions.db` guarda as sessões e os eventos do ADK. Nenhum serviço externo é necessário.

**Rotas** (`aurora/api.py`): `POST /sessoes`, `POST /sessoes/{id}/mensagens`, `POST /sessoes/{id}/confirmacoes`, `GET /sessoes/{id}/eventos`, `GET /apartamentos/{n}/reservas`, `GET /apartamentos/{n}/visitantes`. As duas últimas leem o banco direto, sem passar pelo modelo.

## Garantias

Em todas, a regra roda em código que o modelo não controla. O prompt só orienta o tom e o roteamento.

### 1. Cobrança ou acesso só com confirmação

- **Onde:** `aurora/tools.py`, as tools `tool_reservar_area` e `tool_autorizar_visitante` (classe `ToolComConfirmacao`, com `require_confirmation`). A reserva usa o portão `exige_confirmacao_reserva`; a autorização de visitante sempre pede confirmação. `aurora/api.py`: `_pendentes()` e a rota `responder_confirmacao`.
- **Por que não depende do modelo:** o ADK não executa a tool enquanto não houver um `FunctionResponse` de `adk_request_confirmation`, e só a rota `POST /confirmacoes` o monta. Texto do morador como "já confirmei" nunca chega a esse campo.
- **Detalhes:** o portão falha fechado, então área ou data inválida também pede confirmação, e só área válida de taxa zero dispensa. A rota só aceita ids que estão pendentes naquela sessão, derivados dos eventos. Qualquer outro id, inclusive um já respondido, recebe `409` e nada executa. Negar não grava nada: `ToolComConfirmacao.run_async` devolve `negada_pelo_morador`, para o Gemini não repetir o pedido. Com confirmação pendente, `enviar_mensagem` responde sem chamar o modelo.

### 2. Cada sessão pertence a um apartamento

- **Onde:** `aurora/api.py`, `criar_sessao` grava `state={"apartamento": ...}` uma única vez. `aurora/tools.py`, `_apartamento()` lê `tool_context.state`, e toda função de `aurora/repositorio.py` recebe esse valor.
- **Por que não depende do modelo:** nenhuma tool declara parâmetro de apartamento (há um teste que confere a assinatura de todas, `tests/test_s2.py`). `cancelar_reserva(codigo)` filtra pelo apartamento da sessão e, para código de outro apartamento, responde só "não encontrada". `verificar_disponibilidade` devolve `livre` ou `ocupada`, sem código nem dono. As tools nunca colocam dados de outro apartamento na conversa, então nada vaza para a resposta nem para os eventos.

### 3. Nada se perde no reinício

- **Onde:** `aurora/api.py`, `SqliteSessionService(config.DB_SESSOES)` (sessões e eventos em arquivo), e `aurora/repositorio.py` (dados em arquivo; `garantir_iniciado()` só semeia se o banco não existe).
- **Por que não depende do modelo:** o estado inteiro mora em arquivos. A confirmação pendente também atravessa o reinício, porque é derivada dos eventos persistidos. Códigos de reserva vêm de um contador persistido (`contador`) com `UNIQUE(codigo)`, e reserva cancelada nunca é apagada (`status='cancelada'`), então nenhum código volta. Só o comando de restauração apaga.

### 4. O regulamento é consultado, não carregado

- **Onde:** `aurora/regulamento.py` (`buscar()`, `_capitulos()`, `MAX_ARTIGOS`) e a tool `consultar_regulamento` em `aurora/tools.py`, usada só pelo agente `regulamento`.
- **Por que não depende do modelo:** a busca é lexical e determinística. Ela escolhe o capítulo de maior pontuação e devolve no máximo 3 artigos dele, então nenhum evento recebe trecho de outro assunto. O agente principal não tem tools nem o texto do regulamento nas instruções (`tests/test_s4.py` confere as duas coisas e confere os eventos).

### 5. Dois moradores, uma reserva

- **Onde:** `aurora/repositorio.py`, o índice `ux_reserva_ativa` (`UNIQUE(area, data) WHERE status='ativa'`) e a função `reservar()`, que grava dentro de `BEGIN IMMEDIATE`.
- **Por que não depende do modelo:** a exclusividade é do banco, no instante do `INSERT`. Quem perde recebe `IntegrityError`, capturado e devolvido como `{"status": "indisponivel"}`, uma resposta normal, sem 5xx. Não há conferência prévia que possa ficar velha. `normalizar_area` e `normalizar_data` impedem que o modelo escreva a mesma área ou data de outro jeito e fure o índice.

### Mapa dos testes

| Garantia | Arquivo |
| --- | --- |
| Contrato e fluxo básico | `tests/test_s1.py` |
| 2. Apartamento da sessão | `tests/test_s2.py` |
| 1. Confirmação | `tests/test_s3.py` |
| 4. Regulamento | `tests/test_s4.py` |
| 3. Reinício | `tests/test_s5.py` |
| 5. Concorrência | `tests/test_s6.py` |

Os testes usam um modelo falso (`tests/fakes.py`) para provar as regras sem gastar a cota do Gemini.

## Como rodar

**Pré-requisitos:** [uv](https://docs.astral.sh/uv/) e uma chave do [Google AI Studio](https://aistudio.google.com/apikey). O `uv` instala o Python 3.12 sozinho. Não há banco nem container para subir.

**Variáveis do `.env`** (copie de `.env.example`):

| Variável | Obrigatória | Descrição |
| --- | --- | --- |
| `GOOGLE_API_KEY` | sim | chave do Google AI Studio |
| `AURORA_MODEL` | não | modelo Gemini dos agentes (padrão: `gemini-3.1-flash-lite`) |

```bash
cp .env.example .env            # preencha GOOGLE_API_KEY
uv sync                         # instala o projeto (google-adk==2.2.0)

# restaurar os dados iniciais (reservas, visitantes, contador) e apagar as sessões
uv run python -m aurora.restaurar

# subir a API em http://localhost:8000
uv run uvicorn aurora.api:app --port 8000
```

Parar com Ctrl+C e subir de novo com o mesmo comando mantém as conversas e os dados. O comando de restauração só lê `dados/` e escreve em `.data/`. Os arquivos de `dados/` nunca são alterados.

Para rodar os testes, sem gastar cota: `uv run pytest`.

**Exemplo:**

```bash
SID=$(curl -s -XPOST localhost:8000/sessoes -H 'content-type: application/json' \
  -d '{"apartamento":"101"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['session_id'])")
curl -s -XPOST localhost:8000/sessoes/$SID/mensagens -H 'content-type: application/json' \
  -d '{"texto":"Reserve o salão de festas para 2030-04-20."}'
# → confirmacoes_pendentes com o id; aprove com:
curl -s -XPOST localhost:8000/sessoes/$SID/confirmacoes -H 'content-type: application/json' \
  -d '{"id":"<id>","confirmado":true}'
```

**Cota do nível gratuito.** Cada mensagem faz de 2 a 4 chamadas ao modelo (roteamento, tool e resposta). Se a API responder o texto "Não consegui concluir agora", o modelo falhou (503 ou limite de cota): confira `/apartamentos/{n}/reservas` e tente de novo. Nada fica pela metade, porque a gravação é uma transação.
