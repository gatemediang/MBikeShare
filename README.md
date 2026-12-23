# MBike Share Demand & Pricing Analysis (SQL Server & Power BI)

Analysis of two years of hourly bike share data (January 2021 to December 2022): how demand, revenue and profit changed, when people ride, and whether the price can rise again.

**[Open the live Power BI report](https://app.powerbi.com/view?r=eyJrIjoiMzliNzIyY2UtNWUwOS00Mzc0LWI2YjYtZTAyYzJlYTYxMjcyIiwidCI6IjM5NDUxZTFhLTVlMjYtNGZmOC05MGI1LTJlNmEyOGVlNGQ2MSJ9)** (no sign-in needed)

**[Read the value report (PDF)](docs/mbike_share_Analytics_Value_Report.pdf)**: findings, what they are worth and recommended decisions, in plain English

[![Overview page: riders, revenue, profit and margin, with revenue by month, season and hour](docs/images/1-overview.png)](https://app.powerbi.com/view?r=eyJrIjoiMzliNzIyY2UtNWUwOS00Mzc0LWI2YjYtZTAyYzJlYTYxMjcyIiwidCI6IjM5NDUxZTFhLTVlMjYtNGZmOC05MGI1LTJlNmEyOGVlNGQ2MSJ9)

## Headline results

| | 2021 | 2022 | Both years |
|---|---|---|---|
| Riders | 1,243,103 | 2,049,576 | 3,292,679 |
| Revenue | £4.96M | £10.23M | £15.19M |
| Profit | £3.42M | £7.03M | £10.45M |
| Profit margin | 68.9% | 68.7% | 68.8% |

- Working days peak at 8am and from 5pm to 7pm. Weekends and holidays peak from midday to 4pm.
- Summer is the strongest season, with £4.88M in revenue.
- Registered riders make up 81% of the total.
- Recommendation: raise the price by 10% to 15% and track riders weekly. At +10%, profit stays above the 2022 level unless more than 12.7% of riders leave.

## Report pages

**When people ride**

![Revenue by hour for working days and for weekends and holidays, with revenue by weekday and riders by season](docs/images/2-when-people-ride.png)

**Pricing**

![Year on year results, price rise scenarios and the recommendation](docs/images/3-pricing.png)

**Insights and method**

![Findings, actions and how the figures were made](docs/images/4-insights.png)

## Two versions

**1. Original: SQL Server and Power BI.** The data was loaded into Microsoft SQL Server. [`mbikeshare.sql`](mbikeshare.sql) combines the two years, joins price and cost, and calculates revenue and profit. Power BI imported the result.

**2. Current: Power BI reading from GitHub.** The report in [`powerbi/`](powerbi) reads the CSV files in this repository directly, so it can refresh without a database or a gateway. Power Query does the same combine and join as the SQL, and DAX measures calculate profit, margin, growth and the price scenarios.

The SQL and the current model give the same rows, riders, revenue and profit, in total and by year, month, season, type of day and rider type. The SQL was run in DuckDB for this check.

## Files

| File | What it is |
|---|---|
| `bike_share_yr_0.csv`, `bike_share_yr_1.csv` | Hourly riders by rider type for 2021 and 2022 |
| `cost_table.csv` | Price and unit cost (COGS) for each year |
| `mbikeshare.sql` | The SQL query |
| `powerbi/MBike_Share.pbip` | The current report. Open it in Power BI Desktop and select Refresh |
| `docs/mbike_share_Analytics_Value_Report.pdf` | Value report for non-technical readers |
| `docs/images/` | Screenshots of the four report pages |
| `powerbi/tools/` | Python scripts that generated the first version of the model and report files |

## Limits of the data

- Riders grew 65% in the same year the price rose 25%, but the service was also growing. This does not show that riders ignore price.
- Profit is revenue less cost of goods sold. Other costs are not in the data.
- The weekday and holiday flags do not match the 2021 and 2022 calendar, so the dates appear to have been relabelled from earlier years. The flags are used as supplied.
