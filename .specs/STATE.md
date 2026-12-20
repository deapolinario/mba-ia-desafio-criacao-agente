# Project state

## Decisions

| ID | Decision | Rationale | Status | Date |
| --- | --- | --- | --- | --- |
| AD-001 | Especialistas são `sub_agents` do agente principal (transferência), nunca `AgentTool` | Spike com ADK 2.2.0 em Python 3.12 e SQLite: com `sub_agents` a confirmação pendente aparece nos eventos da sessão e a resposta retoma a tool depois de recriar serviço e Runner; com `AgentTool` o pedido de confirmação não chega aos eventos da sessão pai | active | 2026-12-20 |
| AD-002 | Python 3.12 fixado (`.python-version` e `requires-python`), `google-adk==2.2.0` exato | enunciado exige versão exata; `uv` sem pin escolheu Python 3.15 no spike | active | 2026-12-20 |
| AD-003 | Armazenamento em SQLite: `.data/aurora.db` (domínio) e `.data/sessions.db` (sessões do ADK) | resposta do usuário: "SQLite, um único arquivo"; sem container para o avaliador subir | active | 2026-12-20 |
| AD-004 | Nenhuma tool declara parâmetro de apartamento; o apartamento vem de `tool_context.state["apartamento"]`, e toda função do repositório recebe o apartamento da sessão | Garantia 2 não pode depender do que o modelo escolhe | active | 2026-12-20 |
| AD-005 | Tools que gravam revalidam `area` e `data` no repositório (`normalizar_area`, `normalizar_data`); o portão `require_confirmation` falha fechado | achado crítico da rodada de quebra do plano: o ADK não impõe o `Literal` em tempo de execução | active | 2026-12-20 |
| AD-006 | Testes usam `tests/fakes.py` (modelo falso) para provar regras sem gastar cota; Gemini real só em verificações pontuais | usuário no nível gratuito: "os testes têm que ser econômicos" | active | 2026-12-20 |
| AD-007 | Tools com confirmação usam `ToolComConfirmacao`: negar devolve `negada_pelo_morador` com instrução de não repetir | com o "rejected" padrão do ADK o Gemini repetia a chamada e abria nova confirmação (visto em teste real, 2026-12-20) | active | 2026-12-20 |
