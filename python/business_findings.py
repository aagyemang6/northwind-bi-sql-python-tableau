"""Two business questions on the Northwind sales data, answered from the dashboard's CSV.

1. How dependent is Northwind on a few customers, and which large customers have gone quiet?
2. Why are orders shipped late, and is it a people problem or a process problem?

Reads tableau/data/northwind_sales.csv (one row per order line, built by
export_for_tableau_public.py) and prints every table used in FINDINGS.md.
Only the standard library is used, and the permutation tests use a fixed seed,
so the output is the same on every run.

Usage:
    python python/business_findings.py
"""

import csv
import random
from collections import defaultdict
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "tableau" / "data" / "northwind_sales.csv"
SHUFFLES = 10_000
SEED = 42
QUIET_DAYS = 90  # a customer with no order in this many days before the data ends counts as gone quiet


def load_orders(path=DATA):
    """Collapse order lines into one record per order, with its net sales and dates."""
    orders = {}
    with open(path, newline="", encoding="utf-8") as f:
        for line in csv.DictReader(f):
            o = orders.get(line["Order ID"])
            if o is None:
                o = orders[line["Order ID"]] = {
                    "id": line["Order ID"],
                    "customer": line["Customer Name"],
                    "employee": line["Employee Name"],
                    "country": line["Ship Country"],
                    "ordered": date.fromisoformat(line["Order Date"]),
                    "required": date.fromisoformat(line["Required Date"]),
                    "shipped": date.fromisoformat(line["Shipped Date"]) if line["Shipped Date"] else None,
                    "net": 0.0,
                }
            o["net"] += float(line["Net Sales"])
    for o in orders.values():
        o["window"] = (o["required"] - o["ordered"]).days  # days the customer gave Northwind
        if o["shipped"]:
            o["days_to_ship"] = (o["shipped"] - o["ordered"]).days
            o["late"] = o["shipped"] > o["required"]
    return list(orders.values())


def money(x):
    return f"${x:,.0f}"


def pct(x):
    return f"{x * 100:.1f}%"


def median(values):
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def permutation_p(labels, outcomes, statistic, rng):
    """Share of label shuffles whose statistic is at least the observed one (one-sided)."""
    observed = statistic(labels, outcomes)
    shuffled = list(labels)
    hits = 0
    for _ in range(SHUFFLES):
        rng.shuffle(shuffled)
        hits += statistic(shuffled, outcomes) >= observed - 1e-12
    return observed, hits / SHUFFLES


def chi_square(labels, outcomes):
    """Pearson chi-square for late rate across groups."""
    n, late = defaultdict(int), defaultdict(int)
    for g, y in zip(labels, outcomes):
        n[g] += 1
        late[g] += y
    p = sum(outcomes) / len(outcomes)
    return sum((late[g] - n[g] * p) ** 2 / (n[g] * p * (1 - p)) for g in n)


def rate_gap(labels, outcomes):
    """Late rate of the rush group minus late rate of everyone else."""
    rush = [y for g, y in zip(labels, outcomes) if g]
    rest = [y for g, y in zip(labels, outcomes) if not g]
    return sum(rush) / len(rush) - sum(rest) / len(rest)


def concentration(orders):
    total = sum(o["net"] for o in orders)
    by_customer = defaultdict(float)
    for o in orders:
        by_customer[o["customer"]] += o["net"]
    ranked = sorted(by_customer.items(), key=lambda kv: -kv[1])
    n = len(ranked)
    top20 = round(n * 0.2)

    print("## 1. Customer concentration\n")
    print(f"{n} customers, {money(total)} net sales, {orders_period(orders)}.\n")
    print("| Customers | Share of net sales |")
    print("|---|---|")
    for k in (1, 3, 10):
        print(f"| Top {k} | {pct(sum(v for _, v in ranked[:k]) / total)} |")
    print(f"| Top 20% ({top20}) | {pct(sum(v for _, v in ranked[:top20]) / total)} |")
    print(f"| Bottom half ({n - n // 2}) | {pct(sum(v for _, v in ranked[n // 2:]) / total)} |")

    print("\n**Top-10 share by year** (1996 and 1998 are partial years):\n")
    print("| Year | Customers | Net sales | Top 10 share |")
    print("|---|---|---|---|")
    for year in (1996, 1997, 1998):
        yearly = defaultdict(float)
        for o in orders:
            if o["ordered"].year == year:
                yearly[o["customer"]] += o["net"]
        v = sorted(yearly.values(), reverse=True)
        print(f"| {year} | {len(v)} | {money(sum(v))} | {pct(sum(v[:10]) / sum(v))} |")

    jan_apr = lambda year: [o for o in orders if o["ordered"].year == year and o["ordered"].month <= 4]
    a, b = sum(o["net"] for o in jan_apr(1997)), sum(o["net"] for o in jan_apr(1998))
    print(f"\nJanuary to April net sales: {money(a)} in 1997, {money(b)} in 1998 ({pct(b / a - 1)} growth).\n")

    print("**Top 10 customers**\n")
    print("| Rank | Customer | Net sales | Share | Jan-Apr 1997 | Jan-Apr 1998 | Last order |")
    print("|---|---|---|---|---|---|---|")
    for i, (name, value) in enumerate(ranked[:10], 1):
        cust = [o for o in orders if o["customer"] == name]
        y97 = sum(o["net"] for o in cust if o in jan_apr(1997))
        y98 = sum(o["net"] for o in cust if o in jan_apr(1998))
        last = max(o["ordered"] for o in cust)
        print(f"| {i} | {name} | {money(value)} | {pct(value / total)} | {money(y97)} | {money(y98)} | {last} |")

    end = max(o["ordered"] for o in orders)
    print(f"\n**Customers gone quiet**: no order in the {QUIET_DAYS} days before the data ends ({end}), "
          "compared with how often each one usually orders.\n")
    print("| Customer | Lifetime net sales | Orders | Typical gap (days) | Days since last order |")
    print("|---|---|---|---|---|")
    quiet = []
    for name, value in ranked:
        dates = sorted(o["ordered"] for o in orders if o["customer"] == name)
        since = (end - dates[-1]).days
        if since > QUIET_DAYS:
            gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
            typical = median(gaps) if gaps else None
            quiet.append((name, value, len(dates), typical, since))
    for name, value, count, typical, since in quiet:
        t = f"{typical:.0f}" if typical is not None else "one order"
        print(f"| {name} | {money(value)} | {count} | {t} | {since} |")
    overdue = [q for q in quiet if q[3] is not None and q[4] > 3 * q[3]]
    print(f"\n{len(quiet)} customers have gone quiet, with {money(sum(q[1] for q in quiet))} in lifetime sales "
          f"({pct(sum(q[1] for q in quiet) / total)}). {len(overdue)} of them have gone more than three times "
          f"their usual gap between orders, with {money(sum(q[1] for q in overdue))} in lifetime sales.\n")


def orders_period(orders):
    first = min(o["ordered"] for o in orders)
    last = max(o["ordered"] for o in orders)
    return f"{len(orders)} orders from {first} to {last}"


def late_shipments(orders):
    rng = random.Random(SEED)
    shipped = [o for o in orders if o["shipped"]]
    late = [o for o in shipped if o["late"]]
    total = sum(o["net"] for o in orders)

    print("## 2. Late shipments\n")
    print(f"{len(shipped)} orders shipped; {len(late)} ({pct(len(late) / len(shipped))}) arrived after the "
          f"customer's required date, worth {money(sum(o['net'] for o in late))}. "
          f"{len(orders) - len(shipped)} orders had not shipped when the data ends, none of them past due yet.\n")
    days_late = sorted((o["shipped"] - o["required"]).days for o in late)
    print(f"Median {median(days_late):.0f} days late, longest {days_late[-1]}.\n")

    print("**By the delivery window the customer gave** (required date minus order date):\n")
    print("| Window | Orders shipped | Share of net sales | Median days to ship | Late | Late rate |")
    print("|---|---|---|---|---|---|")
    for w in sorted({o["window"] for o in shipped}):
        g = [o for o in shipped if o["window"] == w]
        all_w = [o for o in orders if o["window"] == w]
        lt = sum(o["late"] for o in g)
        print(f"| {w} days | {len(g)} | {pct(sum(o['net'] for o in all_w) / total)} | "
              f"{median(o['days_to_ship'] for o in g):.0f} | {lt} | {pct(lt / len(g))} |")

    rush_window = min(o["window"] for o in shipped)
    rush_flags = [o["window"] == rush_window for o in shipped]
    outcomes = [o["late"] for o in shipped]
    gap, p_rush = permutation_p(rush_flags, outcomes, rate_gap, rng)
    p_text = f"p < {1 / SHUFFLES:.4f}" if p_rush == 0 else f"p = {p_rush:.4f}"
    print(f"\nRush orders ({rush_window}-day window) are late {gap * 100:.1f} percentage points more often than "
          f"the rest. Permutation test ({SHUFFLES:,} shuffles): {p_text}.\n")

    slow = [o for o in shipped if o["days_to_ship"] > rush_window]
    late_rush = [o for o in shipped if o["window"] == rush_window and o["late"]]
    print(f"The cause is a slow tail, not the deadline: {len(slow)} of {len(shipped)} orders "
          f"({pct(len(slow) / len(shipped))}) took more than {rush_window} days to ship, whatever their window. "
          f"A short window has the least slack to absorb that. The {len(late_rush)} late rush orders were worth "
          f"{money(sum(o['net'] for o in late_rush))}.\n")

    print("**By employee**:\n")
    print("| Employee | Orders shipped | Rush orders | Late | Late rate |")
    print("|---|---|---|---|---|")
    by_emp = defaultdict(list)
    for o in shipped:
        by_emp[o["employee"]].append(o)
    for name, g in sorted(by_emp.items(), key=lambda kv: -sum(o["late"] for o in kv[1]) / len(kv[1])):
        lt = sum(o["late"] for o in g)
        rush = sum(o["window"] == rush_window for o in g)
        print(f"| {name} | {len(g)} | {rush} | {lt} | {pct(lt / len(g))} |")
    chi, p_emp = permutation_p([o["employee"] for o in shipped], outcomes, chi_square, rng)
    print(f"\nDo late rates differ between employees by more than chance? Chi-square {chi:.2f}, "
          f"permutation p = {p_emp:.2f}.\n")

    top10 = sorted({o["customer"] for o in orders},
                   key=lambda c: -sum(o["net"] for o in orders if o["customer"] == c))[:10]
    hit = [o for o in late if o["customer"] in top10]
    print(f"{len(hit)} of the {len(late)} late orders ({pct(len(hit) / len(late))}) went to top-10 customers, "
          f"who place {pct(sum(o['customer'] in top10 for o in shipped) / len(shipped))} of shipped orders.\n")


def main():
    orders = load_orders()
    concentration(orders)
    late_shipments(orders)


if __name__ == "__main__":
    main()
