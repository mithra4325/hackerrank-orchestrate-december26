"""Modular validation, verification, reliability, and CSV checking layer for Gemini agent."""

from .ground_truth import (
    CaseVerificationContext,
    PairGroundTruth,
    build_case_verification_context,
    calculate_objective_value,
)
from .validators import (
    BUDGET_TOLERANCE_USD,
    ValidationReport,
    normalize_decision_payload,
    validate_agent_decision,
    validate_and_correct_capacity,
    validate_budget,
    validate_eligibility,
    validate_evidence,
    validate_objective_and_secondary,
    validate_schema,
)
from .csv_validator import (
    OUTPUT_CSV_COLUMNS,
    format_output_csv_row,
    validate_output_csv,
    write_validated_output_csv,
)
from .reliability import (
    DEFAULT_FALLBACK_MODELS,
    ToolBudgetState,
    build_tool_budget_aware_tools,
    run_validated_agent,
)

__all__ = [
    "BUDGET_TOLERANCE_USD",
    "DEFAULT_FALLBACK_MODELS",
    "OUTPUT_CSV_COLUMNS",
    "CaseVerificationContext",
    "PairGroundTruth",
    "ToolBudgetState",
    "ValidationReport",
    "build_case_verification_context",
    "build_tool_budget_aware_tools",
    "calculate_objective_value",
    "format_output_csv_row",
    "normalize_decision_payload",
    "run_validated_agent",
    "validate_agent_decision",
    "validate_and_correct_capacity",
    "validate_budget",
    "validate_eligibility",
    "validate_evidence",
    "validate_objective_and_secondary",
    "validate_output_csv",
    "validate_schema",
    "write_validated_output_csv",
]
