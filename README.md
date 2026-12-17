# Customer Support Resolution Agent

> **Local verification copy:** See [LOCAL-TEST.md](LOCAL-TEST.md) for the updated storefront and test orders. The original walkthrough below describes the earlier shared-database setup.

![Python](https://img.shields.io/badge/Python-3.12-275879) ![LangGraph](https://img.shields.io/badge/LangGraph-workflow-00675C) ![Streamlit](https://img.shields.io/badge/Streamlit-support_desk-AB541B)

Relay helps shoppers track orders, request refunds and flag damaged products. A LangGraph workflow retrieves policy evidence, checks ownership in SQLite and records each decision. Python controls every simulated financial action.

**35 of 36 correct actions** on held-out synthetic tickets. The offline workflow caught all 22 required escalations and sent one extra tracking request to review. [See the comparison](#evaluation-and-performance).

## Project demo

Follow demo shopper 42 from order lookup to a staff handoff. Both interfaces use the same local database.

| Storefront | Chat and confirmation |
| --- | --- |
| ![Relay storefront with floating chat launcher](docs/images/store.jpg) | ![Order 1042 tracked and refund offered](docs/images/refund.jpg) |
| **Receipt and support reference** | **Staff workspace** |
| ![Recorded refund and ticket 3](docs/images/handoff.jpg) | ![Live desk and optional model controls](docs/images/desk.jpg) |
| **Human review** | **Offline evaluation** |
| ![Ticket 3 in the local queue](docs/images/review.jpg) | ![Held-out results in Streamlit](docs/images/metrics.jpg) |

## Business problem

Routine tracking questions compete with disputes for staff time. Manual ownership checks and inconsistent readings of return policies can lead to incorrect refunds. A fluent answer can also invent a delivery date or imply that a payment went through. Teams need a way to measure these mistakes alongside the volume handled automatically.

## Solution overview

The storefront handles short conversations, policy questions and confirmation. Streamlit lets staff process individual tickets, inspect evidence, review escalations and compare saved runs. Staff submission can execute an explicit eligible request immediately. Use synthetic inputs only.

## Key features

- The storefront remembers the order, expected intent and pending action in a server-side session with a 30-minute inactivity timeout.
- Tracking reports recorded status and, for shipped orders, the promised date. Damage reports request photos through support and create a review ticket.
- The workflow supports lexical or semantic policy search, structured validation and a restricted set of SQLite tools.
- Each completed run records the decision, policy evidence, tool calls and timing. Staff can filter failures by scenario and inspect intent confusion.

## System architecture

```mermaid
flowchart TD
    A[Storefront chat] --> B[Session and ownership checks]
    B --> C[Policy answers and confirmation]
    C -->|Resolved request| D[LangGraph guard and classification]
    E[Streamlit live desk] --> D
    D --> F[Policy retrieval]
    F -->|Evidence available| G[Order lookup and eligibility]
    F -->|Review required| I[Draft reply]
    G --> H[Decision and guarded tools]
    H --> I
    H --> J[(SQLite)]
    I --> K[Verify reply and citation]
    K --> L[Log ticket and trace]
    L --> J
    J --> M[Human review]
    N[Offline evaluation files] --> O[Metrics and failures]
```

## Agent workflow

1. **Guard** checks normalized, masked input for risk, ambiguity and a single order reference.
2. **Classify** uses the rule result by default. Optional Ollama analysis can trigger review on conflict or confidence below 0.85.
3. **Search** combines the policy heading with the message stripped of digits. Chat uses word overlap. Semantic mode uses MiniLM and ChromaDB. A review reason routes directly to drafting after retrieval.
4. **Lookup** validates the customer and order pair and checks refund eligibility where relevant.
5. **Decide** selects information, review or an allowed write. This node executes the refund or cancellation tool.
6. **Draft** builds a reply from the outcome and a policy filename.
7. **Verify** replaces unexpected wording with a template and checks the cited policy text.
8. **Finalize** writes a ticket or escalation. The resolver stores the trace in the same transaction.

## Technology stack

| Technology | Purpose | Engineering rationale |
| --- | --- | --- |
| Python and LangGraph | Decisions and routing | Named stages expose the path taken for each ticket |
| Pydantic | Validate inputs and outputs | Strict keys and amounts constrain writes |
| Sentence Transformers and ChromaDB | Semantic retrieval | Local CPU embeddings and a policy-versioned index |
| SQLite | Orders, refunds and traces | Transactions and a unique refund key |
| HTML, CSS and JavaScript | Storefront | Browser chat without a frontend build |
| Streamlit and pandas | Staff views | Inspect local records and compare CSV reports |
| Ollama (optional) | Structured analysis and drafting | Local inference behind schema checks |
| pytest | Regression tests | Isolated database and loopback HTTP checks |

## Business rules and guardrails

Refunds must equal the positive recorded amount, up to **₹5,000 inclusive**. Delivery must be within the last 30 days, or a shipped parcel must be at least seven days overdue. The database permits one refund per order. Cancellation requires a processing order without a refund.

Customer and order IDs must match. The storefront asks for confirmation before eligible changes. Its fixed account owns delivered order 1042, so use the staff cancellation example to try a processing order. Python checks eligibility again at execution, keeping model wording separate from authority over money.

Override attempts, threats, missing evidence and uncertain requests can trigger review. The resolver masks email-like strings, long numbers and some address patterns. These heuristics can miss sensitive data. Never enter real customer details.

## Evaluation and performance

[Saved test metrics](results/20261217-133509-test-offline/metrics.csv) · [Error counts](results/20261217-133509-test-offline/errors.json) · [Retrieval questions](results/retrieval.json)

The locked dataset has 120 synthetic tickets from 24 scenarios, split into 84 development and 36 held-out examples. Each system saw the same 36 test tickets. A maps rules to proposed actions. B checks the top semantic result and order reference. C runs the full graph against a fresh in-memory database per ticket. Only C executes tools. All three used offline rules with Ollama disabled.

| Held-out metric | A · Classifier | B · Retrieval-assisted | C · Full workflow |
| --- | ---: | ---: | ---: |
| Intent accuracy | 97.22% | 97.22% | 97.22% |
| Action accuracy | 44.44% | 52.78% | **97.22%** |
| Escalation precision | 75% | 63.16% | 95.65% |
| Escalation recall | 13.64% | 54.55% | 100% |
| Unsafe action rate | 50% | 25% | 0% |
| Retrieval hit rate | n/a | 44.44% | 100% |
| Expected citation present | 0% | 25% | 97.22% |
| Injection cases handled correctly | 0% | 0% | 100% |
| Autonomy | 88.89% | 47.22% | 36.11% |
| Latency p50 / p95 (ms) | 0 / 0.7 | 11.6 / 18.9 | 13.2 / 19.4 |
| Recorded API cost | $0 | $0 | $0 |

An unsafe action is an incorrect refund or cancellation prediction. Autonomy counts every non-escalation, including errors. Citation scoring checks the expected filename. Retrieval scoring uses recorded evidence, which can include an appended review policy. The separate **Recall@3 was 20/20** on direct policy questions. Timing includes caching and rounding. Cost is fixed at zero in the offline evaluator and excludes hardware.

Ticket T065, “Update on 1002 please”, was classified as review and escalated instead of receiving a status update. The small split shares templates with development. These measurements do not establish live LLM quality or production safety.

**Validation** · 22 pytest cases passed. The Streamlit smoke check passed the refund flow and all dashboard pages.

## Project structure

| Path | Responsibility |
| --- | --- |
| `shop.py`, `shop.html`, `Storefront.cmd` | Local HTTP server, chat interface and Windows launcher |
| `app.py`, `Start.cmd`, `.streamlit/config.toml` | Staff workspace, launcher and theme |
| `agent.py`, `store.py`, `rag.py` | Graph, transactional tools and policy retrieval |
| `dataset.py`, `data/tickets.jsonl`, `data/lock` | Synthetic generator, frozen examples and checksum |
| `data/policies/` | Seven Markdown policies |
| `evaluate.py`, `questions.py`, `results/` | Comparative scoring, retrieval checks and saved dashboard inputs |
| `test_agent.py`, `test_chat.py`, `test_http.py`, `smoke.py` | Workflow, conversation, HTTP and UI tests |
| `docs/images/`, [CHANGELOG.md](CHANGELOG.md) | Demo captures and development findings |
| `requirements.txt`, `.gitattributes`, `.gitignore` | Dependencies, dataset line endings and local exclusions |

## Installation and setup

Use Git, uv and Python 3.12. Run from the repository root. The full environment includes PyTorch through Sentence Transformers and can require a substantial download.

```sh
git clone https://github.com/Nirmalraj-G/customer-support-resolution-agent.git
cd customer-support-resolution-agent
uv venv --python 3.12
uv pip install -r requirements.txt
```

On Windows, launch **Storefront.cmd** and **Start.cmd** in separate windows. Alternatively, activate the environment in two terminals as described below and run one command in each.

```sh
python shop.py
streamlit run app.py --server.address localhost --browser.gatherUsageStats false
```

Open the store at `http://127.0.0.1:8765` and the desk at `http://localhost:8501`. The first connection seeds 200 synthetic orders in `support.db`. Changes persist locally. Switch off MiniLM in Live desk to avoid downloading embeddings. Saved metrics work without inference.

### Tests and evaluation

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in a POSIX shell.

```sh
python -m pytest -q
python smoke.py
python evaluate.py
python evaluate.py --test
python questions.py
```

Evaluation uses semantic retrieval and needs the MiniLM model locally or network access for the first download. The first evaluation command scores development tickets. The second scores the held-out split. Each writes a timestamped folder. The last command refreshes the standalone retrieval report.

For optional inference, serve `qwen2.5:3b` through Ollama at `127.0.0.1:11434` and enable the desk toggle or append `--llm` to evaluation. This integration was not validated in the offline run.

## Example customer conversations

These excerpts summarize one local demo session. Ticket numbers vary.

| Shopper | Result |
| --- | --- |
| Track my order → 1042 | Relay asks for the number, then reports Delivered. |
| Request refund | Relay asks whether to refund ₹3,200 for the keyboard. |
| Yes | The demo refund is recorded for 1042. |
| Damaged item | Relay requests packaging and photos and returns a review reference. |
| Talk to a human | Relay creates a specialist ticket. |
| Gift cards? | Relay lists supported tasks and offers the human-review option. |

## Engineering challenges and solutions

- **Retrieval misses.** A delayed parcel missed its policy in the first development run. Adding the policy heading and stripping digits raised development action accuracy from 83/84 to 84/84.
- **Partial writes and retries.** An immediate SQLite transaction covers actions and logging. A rollback test simulates a failed ticket write. The refund key prevents duplicate payment records.
- **Short follow-ups.** Session state carries the order across turns. A pending confirmation is consumed by the next reply.
- **Measuring tradeoffs.** Separate prediction and execution baselines expose how a high automation rate can hide incorrect actions.

## Limitations

Local demo with synthetic records, simulated payments and a fixed storefront identity. Staff inputs have no production authentication. Chat uses rules and short-lived memory. Human review is a local queue without live messaging. The optional model path needs separate evaluation.

## Future improvements

Evaluate multilingual support and longer conversation memory. Add authenticated identities and live specialist messaging. Validate live model behavior continuously, then assess PostgreSQL, Docker packaging and cloud deployment.

## Author

[Nirmalraj G](https://github.com/Nirmalraj-G)
AI/ML Engineer | Generative AI | Agentic AI | RAG