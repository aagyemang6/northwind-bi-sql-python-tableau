# Findings: customer concentration and late shipments

Two business questions on Northwind's sales, 830 orders from July 1996 to May 1998 ($1.27 million in net sales). Every number below comes from [python/business_findings.py](python/business_findings.py), which reads the dashboard's CSV and prints the full tables. It uses only the standard library and a fixed seed, so it gives the same output on every run.

## Summary

- **A quarter of sales comes from three customers.** QUICK-Stop, Ernst Handel and Save-a-lot Markets bring in 25% of net sales, and the top 10 of 89 customers bring in 45%. Sales more than doubled year on year (+121% for January to April 1998 against 1997), and the top 10's share rose with it, from 46.5% in 1997 to 54.5% in 1998 so far.
- **One large customer has gone quiet.** Mère Paillarde, the #9 customer ($28,900 in lifetime sales), usually orders every 18 days but has not ordered in 188 days. Five smaller customers are also more than three times their usual gap; with Mère Paillarde, they account for $59,200 in lifetime sales.
- **Late shipments are a process problem, not a people problem.** 4.6% of orders ship late. Orders with a 14-day delivery window are late 17.6% of the time, against 3.7% for 28-day orders and none for 42-day orders. Rush orders are shipped no faster (median 8 days, against 7), so a slow tail that affects every order (12% take more than 14 days) only causes lateness when the window is short. Differences between employees are within what chance would produce.

## 1. Customer concentration

| Customers | Share of net sales |
|---|---|
| Top 1 | 8.7% |
| Top 3 | 25.2% |
| Top 10 | 45.0% |
| Top 20% (18) | 60.1% |
| Bottom half (45) | 12.1% |

| Year | Customers | Net sales | Top 10 share |
|---|---|---|---|
| 1996 (from July) | 67 | $208,084 | 50.1% |
| 1997 | 86 | $617,085 | 46.5% |
| 1998 (to 6 May) | 81 | $440,624 | 54.5% |

**Growth is coming from the biggest accounts.** Nine of the top 10 customers bought more in January to April 1998 than in the same months of 1997, and seven of those more than doubled. That is good news, but it also means losing one of the top three would cost about 8% of sales.

**Customers gone quiet.** 16 customers have not ordered in the 90 days before the data ends, $112,800 in lifetime sales (8.9%). What matters is how unusual the silence is for each one, so the script compares it with each customer's typical gap between orders. Six have gone more than three times their usual gap:

| Customer | Lifetime net sales | Typical gap (days) | Days since last order |
|---|---|---|---|
| Mère Paillarde | $28,872 | 18 | 188 |
| Seven Seas Imports | $16,215 | 29 | 91 |
| Victuailles en stock | $9,182 | 19 | 103 |
| Hungry Coyote Import Store | $3,063 | 38 | 240 |
| Vins et alcools Chevalier | $1,480 | 30 | 175 |
| Lazy K Kountry Store | $357 | 62 | 349 |

## 2. Late shipments

809 orders had shipped by the end of the data, and 37 (4.6%) arrived after the customer's required date. They were a median of 6 days late, at most 23, and worth $66,500. None of the 21 unshipped orders was past due yet.

**The delivery window explains most of it.** Northwind's customers ask for delivery in 14, 28 or 42 days:

| Window | Orders shipped | Share of net sales | Median days to ship | Late | Late rate |
|---|---|---|---|---|---|
| 14 days | 68 | 10.6% | 8 | 12 | 17.6% |
| 28 days | 682 | 82.5% | 7 | 25 | 3.7% |
| 42 days | 59 | 6.9% | 7 | 0 | 0.0% |

Rush orders are late 14.3 percentage points more often than the rest. A permutation test (10,000 shuffles of the rush label) never produced a gap that large, so p < 0.0001.

**Rush orders get no priority.** Their median time to ship (8 days) is the same as everyone else's. The real issue is a slow tail: 96 of 809 orders (11.9%) took more than 14 days to ship, whatever their window. A 28-day window absorbs most of that tail; a 14-day window doesn't. The 12 late rush orders were worth $25,300.

**Employees are not the explanation.** Late rates range from 1.7% (Nancy Davolio) to 9.5% (Anne Dodsworth), but with 42 to 151 orders each, that spread is what chance would produce (chi-square 7.0, permutation p = 0.54). Ranking employees on late shipments would reward and punish noise.

**Large customers are hit in proportion.** 9 of the 37 late orders (24%) went to top-10 customers, who place 24% of orders. They aren't singled out, but each late order risks a disproportionate share of sales.

## Recommendations

1. **Flag 14-day orders when they are entered and pick them first.** Rush orders are 10.6% of sales and about five times as likely to ship late as other orders, yet they wait in the same queue. Bringing their late rate down to the 28-day level would have avoided about 10 of the 12 late rush orders.
2. **Find the cause of the slow tail.** One in eight orders takes more than two weeks to ship. The data here doesn't include the shipper or stock levels, which are the first things to check (the `Shippers` table and `Products.UnitsInStock` are in Northwind but not in this extract).
3. **Call Mère Paillarde this week.** It is ten times its usual gap between orders and was worth $10,400 in January to April 1997. Then add a "days since last order against usual gap" alert for every customer, so the next one is caught at twice the gap, not ten times.
4. **Put a named account owner on the top three.** They are 25% of sales and growing; losing any one of them would cost about 8% of sales.
5. **Don't use late shipments in employee scorecards** until there is enough volume per person to separate skill from luck.

## Limits

- This is Microsoft's sample database, so the patterns are illustrative; the method is the point.
- 1996 and 1998 are partial years, so the by-year shares compare uneven periods. The January to April comparison uses matching months.
- "Late" means shipped after the required date. The data has ship dates, not delivery dates, so true lateness is probably higher.
- With 37 late orders, rates for small groups (one employee, one country) are noisy, which is why the employee comparison is tested against chance before drawing any conclusion.
