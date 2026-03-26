# analytics/

## Purpose
Queries PostgreSQL to compute judge tendency profiles and argument win-rates.
This is the core differentiator of CashFlux — enabling recommendations like
"argument X has 85% success rate with judge Y in área Z".

## Consumes from
- `db/` — `documents` table (judge name, area, outcome, classe metadata)

## Produces to
- `agent/` — win-rate scores used when ranking arguments to include in a draft
- `retrieval/` — win-rate scores used by the reranker
- `interface/` — displayed alongside citations to explain why an argument was chosen

## Files

### `judge_tendencies.py`
Computes per-judge ruling patterns via SQL aggregations:
- GROUP BY judge, area_juridica, outcome
- Examples:
  - "Des. João Marcos Buch upholds lower court decisions in tributário 70% of the time"
  - "2a Câmara Civil maintains CDC art. 14 claims 85% of the time"

Outputs structured `JudgeTendency` Pydantic models.

### `argument_winrate.py`
Calculates win-rate statistics from document metadata:
- GROUP BY judge, area_juridica, classe, outcome
- Cross-filtered by: judge, chamber, legal area, case class

Outputs `ArgumentWinRate` Pydantic models with confidence intervals
based on sample size.

### `query.py`
High-level query interface consumed by the agent and interface layers.
Key functions:
- `get_judge_profile(judge_name)` → full tendency profile for a judge
- `get_best_arguments(judge, area, case_class)` → ranked list of arguments by win-rate
- `get_argument_stats(argument_id, filters)` → detailed stats for a specific argument

## Notes
- Win-rates from public TJSC data only (Base A) are available from Phase 3
- Phase 6 will layer the law firm's own performance on top (Base B)
- Minimum sample size thresholds should be enforced before surfacing a win-rate
