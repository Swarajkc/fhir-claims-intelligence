"""Decision support from already published Gold aggregates. No patient features.

Keep the fitted trend separate from the accounting identity. The former is
an experiment. The latter must always balance to the displayed cent.
"""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP, localcontext
from statistics import linear_regression, mean
from datetime import date
import re

WINDOW = 6
MIN_TESTS = 4
MIN_REPORTS = 30
MODEL = "active-eob-ols-v1"
CENT = Decimal("0.01")


def previous(month):
    year, month = map(int, month.split("-"))
    return f"{year - (month == 1):04}-{month - 1 or 12:02}"


def following(month):
    year, month = map(int, month.split("-"))
    return f"{year + (month == 12):04}-{month % 12 + 1:02}"


def fit(values):
    """One-step OLS estimate using only the six observations supplied."""
    if len(values) != WINDOW:
        raise ValueError("Wrong training window")
    slope, intercept = linear_regression(range(WINDOW), values)
    return max(0.0, intercept + WINDOW * slope)


def workload(counts, cutoff):
    # Keep only the latest contiguous run of sufficiently populated months.
    # Do not stitch across a gap, promote the open month or backfill zeros.
    eligible = sorted(m for m in counts if m < cutoff and re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", m))
    months = []
    for m in reversed(eligible):
        if counts[m] < MIN_REPORTS or (months and previous(months[-1]) != m):
            break
        months.append(m)
        if len(months) == WINDOW + 6:
            break
    months.reverse()
    base = dict(model=MODEL, months=len(months), required_months=WINDOW + MIN_TESTS,
                last_month=eligible[-1] if eligible else None, trials=[], target=None,
                forecast=None, regression_mae=None, naive_mae=None, method="insufficient")
    if len(months) < WINDOW + MIN_TESTS:
        return base
    y = [counts[m] for m in months]
    model_errors, naive_errors = [], []
    for i in range(WINDOW, len(y)):
        fitted = fit(y[i-WINDOW:i])
        model_errors.append(abs(fitted - y[i]))
        naive_errors.append(abs(y[i-1] - y[i]))
        base["trials"].append(dict(month=months[i], actual=y[i], estimate=round(fitted, 2),
                                   baseline=y[i-1], error=round(model_errors[-1], 2)))
    # Use the simpler persistence comparator unless the trend wins on MAE.
    score, naive = mean(model_errors), mean(naive_errors)
    better = score < naive
    target = following(months[-1])
    return {**base, "target": target, "historical": target < cutoff,
            "method": "linear" if better else "last_month",
            "forecast": round(fit(y[-WINDOW:]) if better else y[-1]),
            "regression_mae": round(score, 2), "naive_mae": round(naive, 2)}


def decompose(old, new):
    """Hold prior average fixed for volume, then change the average at new volume."""
    with localcontext() as ctx:
        ctx.prec = 65
        n0, n1 = old["observed_eobs"], new["observed_eobs"]
        a, b = Decimal(old["total_value"]), Decimal(new["total_value"])
        if (min(n0, n1) <= 0 or not a.is_finite() or not b.is_finite()
                or min(a, b) < 0 or old["currency"] != new["currency"]
                or previous(new["billing_month"]) != old["billing_month"]):
            raise ValueError("Incomparable observations")

        def cents(x):
            return x.quantize(CENT, rounding=ROUND_HALF_UP)

        # Allocate any rounding residual to the second effect.
        diff = cents(b) - cents(a)
        volume = cents(a * (n1 - n0) / n0)
        return dict(month=new["billing_month"], prior=old["billing_month"],
                    currency=new["currency"], before=n0, after=n1,
                    old_amount=str(cents(a)), new_amount=str(cents(b)),
                    old_mean=str(cents(a/n0)), new_mean=str(cents(b/n1)),
                    delta=str(diff), volume=str(volume), average=str(diff-volume),
                    missing_dates=n1-new["dated_payments"])


def review(data):
    """Both paths use the same validated snapshot. No write, training file or network."""
    as_of = date.fromisoformat(data["meta"]["as_of_utc"][:10])
    cutoff = as_of.strftime("%Y-%m")
    counts = Counter()
    for row in data["claims"]:
        if row["status"] == "active":
            counts[row["billing_month"]] += row["eob_count"]
    payments = {}
    for row in data["financials"]:
        month = row["billing_month"]
        if (row["metric_code"] != "REPORTED_PAYMENT" or row["observed_eobs"] <= 0
                or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month) or month >= cutoff):
            continue
        key = (row["currency"], month)
        if key in payments:
            raise ValueError("Repeated monthly payment group")
        payments[key] = row
    bridges = [decompose(payments[(code, previous(m))], payments[(code, m)])
               for code, m in sorted(payments, reverse=True) if (code, previous(m)) in payments]
    return dict(cutoff_month=cutoff, unknown_active=counts["UNKNOWN"],
                workload=workload(counts, cutoff), comparisons=bridges)
