# Marketing Campaign Budget Allocation Agent (HackerRank Orchestrate · Dec 2026)

An evidence-driven AI marketing budget allocation agent built with **Google Gemini (`google-genai`)**, **read-only SQLite evidence retrieval**, **independent Python multi-layer validation**, and **atomic resumable checkpointing**.

---

## Problem Overview

Given 500 client budget allocation requests across 30 marketing campaigns (`dataset/marketing_requests.csv`), the agent must recommend which client ads to fund, in which eligible scopes (markets, audiences, platforms, placements), and how much budget to allocate while strictly enforcing:

- Temporal cutoffs (`as_of`, including `effective_on <= as_of` and `reported_on <= as_of` on ad limits).
- Primary objectives (`cost_per_outcome`, `net_value`, `max_confirmed_outcomes`).
- Secondary metric hard constraints (`<=` or `>=` limits on settled metrics).
- Strict `$0.000001` budget reconciliation (`sum(allocations) + unallocated_budget_usd == budget_usd`).
- Non-funding of competitor (`peer`) ads and explicit distinction of `confirmed`, `pending`, `unavailable`, `partial_window`, and `projected` outcomes.

Full challenge specifications are preserved under [`problem-statement/`](problem-statement/).

---

## Repository Structure

```text
.
├── README.md
├── AGENTS.md
├── .gitignore
├── .env.example
├── requirements.txt
│
├── problem-statement/          # Original challenge specs & reference docs
│   ├── problem_statement.md
│   ├── SUBMISSION.md
│   ├── agent_trace_instructions.md
│   └── output_json_reference.md
│
├── code/                       # Production agent, storage, validation & evaluator
│   ├── main.py                 # Retrieval, Approach A prompt, 8 tools, Gemini loop, CLI
│   ├── storage.py              # Atomic checkpointing, corruption recovery, CSV export
│   ├── validation/             # Independent deterministic validators & session recovery
│   └── evaluation/             # Official evaluator (main.py) & final reports
│
├── dataset/                    # Kickoff SQLite DBs, CSVs, briefs, media (~25 MB)
├── documentation/              # Architecture, workflow, tools, validation & run history
├── experiments/                # Preserved ML (REMOVE ML), context-strategy & pilot studies
├── logs/
│   ├── development/            # Append-only development log (log.txt)
│   └── production-runs/        # Persisted per-case traces & checkpoint_state.json
├── outputs/
│   └── output.csv              # Reconstructed validated production rows (52 / 500)
└── tests/
    └── test_suite.py           # 23 offline unit, boundary, negative, storage & regression tests
```

---

## Architecture & Workflow

1. **Deterministic Request Parsing (`code/main.py` -> `parse_and_validate_request`):** Normalizes requests, validates ISO dates and permitted objectives/operators, and flags missing unit-economics fields as explicit ambiguities without inventing values.
2. **Approach A Full Initial Context (`retrieve_case_evidence` -> `build_approach_a_prompt`):** Preloads the campaign brief, eligible/ineligible scopes, separated client vs. peer benchmark ads, and `as_of`-filtered delivery, outcome, limit, secondary, A/B test, video segment, and peer benchmark evidence across all 8 read-only SQLite databases in `dataset/`.
3. **Gemini Decision & 8 Evidence Tools (`run_agent_loop` -> `build_agent_tools`):** Executes `models/gemini-3.5-flash-lite` (`temperature=0.0`) with budget-tracked access to `get_campaign_brief`, `get_scope_performance`, `get_ad_limits`, `get_creative_details`, `inspect_creative` (multimodal image/video inspection), `get_ab_test_evidence`, `get_video_segment_evidence`, and `get_peer_benchmarks`.
4. **Independent Python Validation & Session Regeneration (`code/validation/`):** Verifies JSON schema, budget reconciliation, DB eligibility allowlists, ad/scope capacities, secondary hard limits, objective math, and `as_of` source IDs. Invalid responses trigger full-JSON regeneration inside the same live Gemini `chat` session.
5. **Atomic Checkpointing (`code/storage.py`):** Persists every completed or failed case atomically to `logs/production-runs/cases/<case_id>.json`, prevents overwriting valid results with later failures, and reconstructs `outputs/output.csv` strictly from validated decisions.
6. **ML Isolation:** Experimental ML models in `experiments/ml/` (`REMOVE ML` verdict in [`experiments/ml_ab_experiment/ml_gemini_ab_experiment.md`](experiments/ml_ab_experiment/ml_gemini_ab_experiment.md)) are **never** imported or used in production.

See [`documentation/`](documentation/) for detailed component docs.

---

## Setup & Configuration

1. Clone the repository and install Python 3.11+ dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Configure your Gemini API key locally (never commit `.env`):
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set `GEMINI_API_KEY=<your_key>`.

---

## Running, Evaluating & Testing

Run all commands from the repository root:

- **Run offline unit, boundary, negative, storage & 37-sample regression tests (zero API calls):**
  ```bash
  python tests/test_suite.py
  ```
- **Reconstruct `outputs/output.csv` offline from persisted validated checkpoints:**
  ```bash
  python code/main.py --export-only
  ```
- **Run the official evaluator (`code/evaluation/evaluation.md` & `code/evaluation/usage_report.md`):**
  ```bash
  python code/evaluation/main.py
  ```
- **Probe live API or resume production execution from checkpoint:**
  ```bash
  python code/main.py --probe-only
  python code/main.py
  ```

---

## Current Production Status

- **Completed & Validated Scored Cases:** **`52 / 500`** (`case_36` through `case_103`, `0` failed, `448` pending `case_106`–`case_643`).
- **Offline Regression & Tests:** **`37 / 37`** worked sample reference cases pass (`L1 = $0.0`); **`23 / 23`** offline tests pass.
- **API Usage (Persisted `52` Cases):** `212` model calls, `1,942,262` input / `181,725` output / `2,123,987` total tokens (`$0.00` Free Tier).
- **Note:** `outputs/output.csv` contains strictly the `52` validated rows completed before stopping due to Free-Tier API quota constraints; remaining `448` pending cases are omitted rather than fabricated.
