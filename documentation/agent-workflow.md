# Agent Workflow

1. **Request Parsing:** `parse_and_validate_request` normalizes structured fields, validates ISO dates, objectives (`cost_per_outcome`, `net_value`, `max_confirmed_outcomes`), and secondary operators (`<=`, `>=`), and flags blank unit-economics ambiguities without inventing values.
2. **Approach A Context Assembly:** Preloads campaign brief, eligible/ineligible scopes, separated `campaign_ads` vs. `peer_ads_benchmarks_only`, and `as_of`-filtered deliveries, ad limits (`effective_on <= as_of` and `reported_on <= as_of`), outcomes, secondaries, A/B tests, video segments, and peer benchmarks.
3. **Gemini Decision & Optional Tool Calls:** `run_agent_loop` runs `models/gemini-3.5-flash-lite` (`temperature=0.0`, `response_mime_type="application/json"`) with all 8 tools available via `AutomaticFunctionCallingConfig`.
4. **Independent Validation & Regeneration:** Python checks schema, budget (`$0.000001`), allowlist eligibility, capacities, secondary hard limits, objective math, and source grounding. Invalid responses trigger full-JSON regeneration inside the same Gemini `chat` session (`max_regenerations=2`).
5. **Persistence & Export:** Validated decisions persist atomically to `logs/production-runs/cases/<case_id>.json` and `outputs/output.csv`.
