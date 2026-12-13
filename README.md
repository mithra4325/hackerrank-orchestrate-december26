# My Project Journal — HackerRank Orchestrate
## Building an AI Agent for Campaign Budget Allocation

This is my personal record of how I built the project, the decisions I made, the experiments I tried, what worked, and what I would change.

---

# 1. The problem

The HackerRank Orchestrate challenge involved building an AI agent that could make advertising campaign budget allocation decisions.

The agent had to understand campaign objectives, retrieve relevant data, consider budget and placement constraints, evaluate advertisements, and produce evidence-backed allocation decisions.

The project used eight SQLite databases:

1. `case_scopes`
2. `ad_limits`
3. `ads`
4. `delivery_report`
5. `outcome_reports`
6. `secondary_reports`
7. `ab_tests`
8. `video_segment_metrics`

The output had to contain structured allocations, metrics, comparisons, evidence references, and a rationale.

An important requirement was distinguishing between `confirmed`, `pending`, `unavailable`, `partial_window`, and `projected` metrics. Missing evidence could not be treated as proof of compliance.

# 2. Core architecture

**Main decision: Gemini makes the decisions; Python handles retrieval, execution, validation, and persistence.**

I did not want to replace the LLM with a deterministic allocation algorithm.

```text
Campaign Request
       |
       v
Python Application
       |
       v
Gemini LLM
       |
       v
Tool Selection
       |
       v
Python Tool Functions
       |
       v
SQLite Databases
       |
       v
Retrieved Evidence
       |
       v
Gemini Evaluates Options
       |
       v
Structured Allocation
       |
       v
Independent Python Validation
       |
       +------ Invalid -> Regeneration
       |
       v
Persistent Storage
       |
       v
CSV Export
```

We chose **Approach A: Full Context** for the production agent. The application prepares the relevant case context, and Gemini can request additional information through tools.

The model is responsible for interpreting the request and making the allocation decision. Python is responsible for checking whether the result satisfies the required rules.

# 3. Technology

| Component | Technology |
|---|---|
| LLM | Google Gemini |
| Application | Python |
| Database | SQLite |
| Model integration | `google-genai` |
| Tool execution | Python functions |
| Validation | Independent Python validators |
| Persistence | JSON checkpoints and CSV |
| Testing | Python test suite |
| Version control | Git and GitHub |

# 4. Agent execution process

1. **Request:** Load the campaign case and its requirements.
2. **Context:** Prepare the relevant information for Gemini.
3. **Tool selection:** Gemini decides what information it needs.
4. **Retrieval:** Python executes the requested tools against the SQLite databases.
5. **Evaluation:** Gemini examines the retrieved evidence and campaign constraints.
6. **Decision:** Gemini produces structured allocations and explanations.
7. **Validation:** Python checks the schema, budget, eligibility, capacity, constraints, evidence references, temporal correctness, and objective calculations.
8. **Recovery:** Invalid outputs can be regenerated using the existing session context.
9. **Persistence:** Validated results are saved and exported.

The budget reconciliation tolerance is `$0.000001`.

The system also uses atomic writes, case-level result files, checkpoint recovery, and CSV reconstruction. Previously successful cases are preserved when a run is interrupted.

# 5. ML experimentation

I explored ML-based approaches alongside the LLM agent. The project contains historical ML experiments, a separate ML A/B experiment, and comparison studies.

The purpose was to investigate whether a more conventional ML-based approach could help with campaign allocation and how it would compare with the LLM-driven approach.

However, I eventually kept these experiments separate from production.

**The production agent does not use the experimental ML pipeline.** Its decision-making remains Gemini-based, with Python handling tools and validation.

This separation was deliberate. I did not want experimental models or unfinished ML logic silently influencing production decisions.

### What I learned from the experimentation

ML and LLM-based agents solve different parts of the problem.

- An ML model learns patterns from data and produces predictions or scores based on its training.
- An LLM interprets instructions, works with retrieved context, and makes decisions using its language and reasoning capabilities.
- Neither automatically guarantees the best allocation.

An ML model could potentially help rank advertisements or predict outcomes, but those predictions would still need to be evaluated against campaign constraints and actual evidence.

The experiments were useful for exploring alternatives, but they did not establish that the ML approach was superior. I preserved the work rather than treating an experimental result as a production improvement.

# 6. Fallback and recovery limitations

One of the important limitations of this project is how the agent handles failure and regeneration.

When Gemini produces an invalid result, the system can attempt to regenerate it using the existing session context.

This improves the chance of obtaining a valid result, but it introduces an important distinction:

**Regeneration is not necessarily optimization.**

The fallback mechanism is primarily designed to correct outputs that fail validation. It is not an independent search algorithm that explores every possible allocation and selects the globally best one.

For example:

- Gemini proposes an allocation.
- Python checks whether it satisfies the constraints.
- If it fails, Gemini receives the validation feedback.
- Gemini produces a revised allocation.
- Python checks it again.

If the revised allocation passes, the system can accept it.

But passing validation does not establish that the allocation is the best possible one.

Other limitations:

- Regeneration depends on Gemini being available.
- API quota exhaustion can interrupt recovery.
- Repeated model calls consume additional tokens.
- A valid but mediocre allocation may pass validation without being reconsidered.
- The system does not exhaustively compare all feasible allocation combinations.
- A successful validation result is not proof of maximum campaign performance.

The fallback mechanism improves reliability of output generation, not guaranteed decision optimality.

# 7. Accepted solution versus best solution

This is one of the biggest things I learned from building the agent.

**My agent currently looks for an acceptable solution, not necessarily the best solution.**

These are two very different objectives.

An acceptable solution:

- Satisfies the budget.
- Uses eligible advertisements.
- Respects placement and capacity restrictions.
- Satisfies the required constraints.
- Has valid evidence references.
- Passes independent validation.

The best solution would require something more:

- Exploring multiple feasible allocations.
- Comparing their expected outcomes.
- Evaluating trade-offs between advertisements.
- Considering the primary objective and secondary constraints together.
- Measuring how much better one allocation is than another.
- Selecting the strongest candidate based on a clearly defined objective.

Currently, Gemini can make a reasonable decision using the information it retrieves. But it does not necessarily explore enough alternatives to establish that its choice is optimal.

A decision can be completely valid and still leave performance on the table.

For example, two allocations could both satisfy every constraint, but one might produce a better expected campaign outcome. If the agent only generates the first acceptable allocation and stops, it may never discover the better one.

This is an important limitation to remember when evaluating the agent's intelligence.

**Constraint satisfaction is not the same as optimization.**

# 8. Token consumption and API limitations

I underestimated token consumption significantly.

Initially, I focused on getting the agent to work: giving Gemini the context, allowing it to call tools, retrieving results, generating decisions, and correcting invalid outputs.

I did not properly account for the token cost of each individual prompt and the entire agent execution cycle.

This became a major limitation during production.

A single case was not necessarily one model request. Depending on the execution path, it could involve:

- An initial prompt containing the campaign context.
- One or more tool-selection responses.
- Tool results returned to Gemini.
- Additional model turns.
- A final structured response.
- Validation feedback.
- Regeneration attempts.
- Repeated context within the same session.

Consequently, the total token consumption was much higher than I initially anticipated.

### Recorded production usage

At an earlier production checkpoint, the recorded usage was:

| Metric | Recorded usage |
|---|---:|
| Input tokens | 1,799,262 |
| Output tokens | 170,802 |
| Total tokens | 1,970,064 |
| Tool calls | 94 |
| Persisted model calls | 195 |
| Observed API cost | $0 (Free Tier) |

These figures belong to that earlier checkpoint, not necessarily the final 103-case state.

The main mistake was treating token usage as something to inspect after implementation rather than something to design around from the beginning.

### What I should have considered earlier

- How many tokens does one case consume?
- How much context is sent repeatedly?
- How large are tool responses?
- How many model turns does a normal case require?
- How often does regeneration happen?
- Does the model need the entire retrieved result or only relevant fields?
- How does token consumption change when processing hundreds of cases?

The free-tier API limits made this especially noticeable. Production runs had to be interrupted, resumed, and continued using saved checkpoints.

The project demonstrated that a technically functional agent can still be expensive or impractical to run at scale.

**Token efficiency needs to be an architectural consideration, not an afterthought.**

# 9. Production execution

The production run was divided into multiple sessions because of Gemini quota limitations and temporary API failures.

The implementation preserved successful cases, resumed from checkpoints, retried recoverable failures, and regenerated the CSV from validated results.

The latest progress I reported was **103 completed test cases**. The actual current count should be checked against `logs/production-runs/` and `outputs/output.csv`.

The project was not completed by replacing Gemini with a deterministic solution when API limits were reached.

# 10. Validation and testing

The project has separate validation and testing layers.

| Check | Recorded result |
|---|---|
| Offline test suite | 23/23 passed |
| Sample regression | 37/37 passed |
| Sample ground-truth L1 difference | $0.00 |
| Production evaluation | 52/52 passed at an earlier checkpoint |
| Production CSV at cleanup | 52 validated rows |

These are historical verification results, not a claim that every figure reflects the latest 103-case state.

The evaluator checks schema, constraints, evidence, and objective calculations.

An important distinction: passing the evaluator does not necessarily mean the agent found the optimal business decision. It means the completed output passed the evaluator's checks.

# 11. Project structure

```text
hackerrank-orchestrate-december26/
│
├── README.md
├── MY_PROJECT_JOURNAL.md
├── .env.example
├── .gitignore
├── requirements.txt
├── AGENTS.md
│
├── code/
│   ├── main.py
│   ├── storage.py
│   ├── evaluation/
│   └── validation/
│
├── dataset/
│
├── problem-statement/
│
├── documentation/
│
├── experiments/
│   ├── comparisons/
│   ├── ml/
│   ├── ml_ab_experiment/
│   └── validation_pilot/
│
├── logs/
│   ├── development/
│   └── production-runs/
│
├── outputs/
│   └── output.csv
│
└── tests/
    └── test_suite.py
```

- `code/`: Production agent, storage, evaluation, and validation.
- `dataset/`: Supplied campaign data.
- `problem-statement/`: Original challenge requirements.
- `documentation/`: Technical explanations.
- `experiments/`: ML experiments and comparisons, separate from production.
- `logs/`: Development history and production checkpoints.
- `outputs/`: Generated results.
- `tests/`: Offline tests.

# 12. What I want to improve

The next improvements should address the actual limitations I discovered:

1. **Optimization:** Make the agent compare multiple feasible allocations instead of stopping at the first acceptable one.
2. **Token efficiency:** Measure token usage per case and reduce unnecessary context and repeated tool responses.
3. **Fallback quality:** Distinguish between correcting invalid output and improving a valid but mediocre decision.
4. **Evaluation:** Measure decision quality separately from constraint satisfaction.
5. **Observability:** Track tool calls, model turns, tokens, retries, validation failures, and regeneration outcomes per case.
6. **Evidence quality:** Examine whether the model actually uses retrieved evidence to justify its decisions.

# 13. Final takeaway

The biggest lesson from this project is that making an LLM produce a valid answer is not the same as building an agent that consistently makes the best decision.

I built a system that retrieves real data, uses tools, makes campaign allocation decisions, validates its outputs, and preserves progress.

But I also discovered its limitations: fallback does not guarantee optimization, passing validation does not prove optimality, and token consumption can become a serious scaling problem.

**The agent works toward finding a valid decision. My next challenge is making it search for a better one, efficiently.**
