# Independent Validation System

Implemented in `code/validation/`:

- **Schema (`validate_schema`):** Verifies required keys, types, `metric.status` enums, and `comparisons` (`status="analyzed"` requires a real `ab_tests.comparison_id`; `status="proposed"` requires `null`).
- **Budget (`validate_budget`):** Enforces `abs((sum(allocations) + unallocated_budget_usd) - budget_usd) <= $0.000001` and rejects negative amounts.
- **Eligibility (`validate_eligibility`):** Enforces DB-derived `allowlist_pairs` and rejects peer ads, `eligible == 0` scopes, and wrong-campaign ads.
- **Capacity (`validate_and_correct_capacity`):** Enforces ad caps, scope caps, `remaining_capacity`, and multi-ad scope sums; trims only small sole-ad overages (`<= $10` or `<= 15%`) and triggers regeneration on material conflicts.
- **Objective & Secondary (`validate_objective_and_secondary`):** Treats secondary constraints as hard limits; recalculates `cost_per_outcome`, `net_value`, and `max_confirmed_outcomes`; rejects numeric CPO on zero/pending outcomes.
- **Evidence (`validate_evidence`):** Rejects post-`as_of` IDs, unknown `source_id`s, numeric reporting of unsettled outcomes, and contradictory rationales.
