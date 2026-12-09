# Car rental support agent

A Python CLI prototype for extension and cancellation using OpenAI function calling, a FastAPI mock customer API, and JSON business policies. API contracts and policies are assumptions for this exercise, not actual customer specifications.

## Run
Python 3.10+. Create a virtual environment, install `pip install -r requirements.txt`, copy `.env.example` to `.env` and supply your OpenAI key. Start `python -m uvicorn mock_api:app --port 8000` in one terminal and `python agent.py` in another. Swagger: http://127.0.0.1:8000/docs. Run `python -m pytest -v` for offline tests. Restart backend to reset data.

## Architecture
CLI -> agent.py (conversation, bounded tool loop, confirmation) -> tools.py -> api_client.py (HTTP) -> mock_api.py (rules and in-memory state); knowledge.py retrieves policies.json. models.py validates structured data. The LLM cannot commit transactions directly. Backend enforces ownership, eligibility, stale quote checks, five-minute expiration and duplicate commit protection. GET requests retry transient failures; writes are not automatically retried. Ambiguous commits trigger a read-only status check; unresolved outcomes block further operations in the current session. Application logs include session identifiers, tool names, HTTP status and transaction outcomes, not raw prompts or credentials.

## Demo
- Extend R1001 by two days ($120), enter QUOTE to review, CONFIRM to commit. Retrieve rental to verify return date 2027-01-12.
- Cancel R1002 ($25), CONFIRM. NO or CHANGE discards a quote. Other ambiguous input discards the quote for safety.
- Cancel active R1001 (ineligible); retrieve R1003 (not owned); R9999 (missing).
- Retrieve FAIL500, FAIL429, FAILJSON or FAILTIMEOUT to simulate backend errors. Timeout demo can take about 16 seconds.

## Limitations and handoff
Fixed demo customer identity is not real authentication. Storage, quote expiry and idempotency are process-local. Human escalation is advice, not an integrated handoff. Policy lookup is exact topic matching; policy-first tool ordering is prompt-guided, not enforced. Backend independently validates critical rules. Confirmation is an explicit command, not arbitrary natural language; only supported quote-review phrases retain a pending quote. Logs are plain-text key/value events, not a centralized observability system. Status recovery is tested with mocked transport; no real external customer system is connected. Session uncertainty protection is lost on restart. Offline tests do not measure live LLM quality. Production needs durable transactional storage, authentication, authorization, availability checks, secure telemetry, escalation integration and conversational evaluations. Do not include .env or venv in submission.
