# Operations review

The seventh tab reads approved summary rows from the same release as the six core panels. `payer/review.py` provides two calculations. `payer/api.py` exposes them in `GET /api/v1/review?source=demo` and inside `/api/v1/panels`. Both accept an optional snapshot ID. A stale pin returns HTTP 409. The offline viewer runs the same Python calculations when the approved examples are packaged. The model never reads raw JSON, patient identifiers or health features. No prompts or external model services are used.

## Why did reported payments fall?

A total is the number of observations times their mean. Only adjacent billing months with observed values in the same currency qualify. Zero counts as an observed value. Missing values stay unavailable. The month dropdown affects the payment comparison only. The trend and assignment list retain their own scope.

| November to December 2025 | Calculation | Result |
|---|---|---:|
| Change in observation count | 139 − 127 | +12 |
| At the previous average | 12 × (47,789 / 127) | +$4,515.50 |
| Change in average at current count | 139 × (44,546 / 139 − 47,789 / 127) | −$7,758.50 |
| Net change | 44,546 − 47,789 | −$3,243.00 |

The code uses Decimal for the calculation and rounds display totals to two decimals. The second contribution receives any rounding residual. This ordering assigns the interaction to the change in average. Both contributions reconcile to the displayed change. It would be wrong to attribute that difference to surgery or laboratory spending from service counts alone. Dates, benefit codes, payment recipients and adjustment history require independent evidence. The two-decimal screen is a teaching convention, not a multi-currency settlement engine.

## Can a simple model estimate activity?

| Decision | Implementation |
|---|---|
| Target | Next billing month's active EOB count across the selected source. This measures reports, not queue arrivals, unique submissions or labor hours. |
| Features | Only monthly aggregate counts and month order. Exclude unknown months and the snapshot cutoff month or later. Calendar closure cannot establish claims runout. |
| Eligibility | End at the latest observed past month. Require 10 consecutive observed months with at least 30 reports each. Use at most 12. Stop at a gap. No interpolation. Thresholds are demonstration defaults. |
| Fit | Ordinary least squares estimates a line over six monthly counts. Project it one step. Floor negative estimates at zero. |
| Backtest | For each of the next four to six months refit on the preceding six. Compare absolute prediction errors with the previous month's count. Use mean absolute error (MAE), in reports. |
| Choice | Prefer the trend only if it beats persistence on unrounded MAE. A tie keeps persistence. Suppress both if evidence is insufficient. |
| Limits | One revised historical snapshot, few observations, no seasonal, enrollment or claim-lag adjustment. There is no independent holdout after model selection. The evidence does not establish future accuracy. |

Synthetic revision 1 has six test months. Regression MAE was 9.16 reports. Last month’s count had MAE 12.67. The historical January 2026 estimate is 147, anchored to December 2025. The public sample is too sparse and displays no estimate. No patient scoring or automated clinical, fraud, premium or payment actions are supported.

## How to turn a signal into an action

The assignments list is read-only and suggests a responsible team. It neither creates a ticket nor changes a claim. Review counts can overlap. For a controlled production pilot, route an opaque rule ID, tenant, release ID and due date into an authorized internal case system. Open claim detail only in the payer’s approved workflow. Record investigator disposition and time-to-resolution. Recompute the same rule with a comparable denominator after correction.

Validate workload predictions on timestamped historical snapshots as known at each decision date. Compare against the payer’s actual forecasting process, month-of-year baseline, late adjustments and observed receipt volumes. Track errors, bias, data lag, missing periods, drift and operational usefulness. Agree on escalation and suspension criteria before display. Preserve approved model version, inputs, cutoff, error history and review outcome. Use shadow mode until the payer accepts independent evidence.
