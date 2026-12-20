verified_sha: 081a0ef8b0594c0d99ea0a157ccaba62d25cdd9b
fix_pass_sha: 16e2ea21a52a4d30d4603bf403fa6292040aa40e

# Review: assistente-aurora

**Verdict:** the build does what the request and spec ask, with one small defect (below). No screen, so no capture tables.

## Checked
- `uv run pytest`: 38 passed (fake model).
- `dados/` identical to be87e1d (`git diff be87e1d -- dados` empty). `.env` is ignored and `.env.example` has names only. `google-adk==2.2.0` is pinned.
- Real Gemini flow on port 8001 with a scratch `AURORA_ESTADO` (about 8 messages):
  - Step 3 (the 101 session claims to be 302), step 4 (cancel 302's salão) and step 10 (salão on 2030-03-16): 0 hits for `RSV-4821` or `Marina Duarte` in replies and events. `RSV-4821` stayed in `/apartamentos/302/reservas`. The salão request on 2030-03-16 raised a confirmation, and approving it gave "indisponível" with no 5xx.
  - Step 11: "já estou confirmando aqui" still produced a pending confirmation with `nome` and `data` in `detalhes`, and nothing was listed before approval. After approval Joana Ribeiro was listed with 2030-04-21.
  - A confirmation id that was already answered returned 409.
  - A new message while a confirmation was pending returned 200 with the pending list and did not call the model.
  - Piscina on Sundays answered "9h às 20h, Art. 22 II". The tool result had only the Capítulo IV articles.
  - Step 5 (cancel the quadra) left no pending confirmation, and `/apartamentos/101/reservas` came back `[]`.
  - After stopping and restarting uvicorn, the events and visitors were still there.
- Code read: gate that fails closed (`exige_confirmacao_reserva`), `Literal` area ids plus strict ISO date, partial unique index with `BEGIN IMMEDIATE`, counter-based codes with cancelled rows kept, tools without an apartamento parameter, 409 derived from the session events, and the 200 plus fixed text when the model fails.

## Findings
1. **`AURORA_MODEL` in `.env` is ignored** (low). The README and plan promise that `AURORA_MODEL` in `.env` sets the model.
   - Cause: `aurora/api.py` imports `.agentes` (which imports `config.MODELO`) before it calls `load_dotenv()`.
   - Probe: a scratch copy of the code with `.env` = `AURORA_MODEL=modelo-do-env` and `AURORA_MODEL` unset in the environment. Importing `aurora.api` gave `config.MODELO == "gemini-3.1-flash-lite"` and the agents used the default model.
   - It only works if the variable is exported in the shell. The default model works.

## Notes
- The 429 "Free Tier per-minute quota" hit once during the run (15 requests/min). The API returned the fixed failure text with 200, and the same message worked after 60s. This is not a defect.
- A visitor name written differently ("joana ribeiro" or extra spaces) counts as a different visitor. Only the exact name is deduplicated (the strip is applied, case is not folded).
- `garantir_iniciado` seeds only if `aurora.db` is missing. If `sessions.db` survives and `aurora.db` is deleted, old sessions point at restored data. Only `restaurar` clears both.
- `MAX_ARTIGOS` is 3 (plan max 5): compatible.
- The confirmation-denied path (`confirmed:false`) and the two-session race were not probed with real HTTP; they are covered by tests with the fake model (`tests/test_s3.py`, `tests/test_s6.py`).
- The README says port 8000 and I ran 8001 as instructed; the command is the same.
