# System Architecture

- **Core Agent & Data Layer (`code/main.py`):** Read-only SQLite connectors (`dataset_connections`), request normalization (`parse_and_validate_request`), Approach A full-context builder (`retrieve_case_evidence`, `build_approach_a_prompt`), 8 evidence tools (`build_agent_tools`), and `google-genai` session loop (`run_agent_loop`).
- **Atomic Storage & Resumable Runner (`code/storage.py`):** `CaseExecutionStore` and `run_production_workload` persisting case records and checkpoints under `logs/production-runs/` and exporting validated CSV rows to `outputs/output.csv`.
- **Independent Verification (`code/validation/`):** Deterministic truth builder (`ground_truth.py`), multi-layer validators (`validators.py`), CSV verifier (`csv_validator.py`), and session-preserving regeneration wrapper (`reliability.py`).
- **Official Evaluator (`code/evaluation/main.py`):** Audits production and sample runs, generating `evaluation.md` and `usage_report.md`.
- **ML Isolation:** Experimental ML code under `experiments/ml/` is strictly isolated and never imported or called in production.
