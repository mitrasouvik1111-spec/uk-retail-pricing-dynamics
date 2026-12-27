# How UK shops actually set prices: 9.6 million ONS price quotes, 2019–2025

Every month the Office for National Statistics sends collectors into thousands of UK shops to record the price of the same products. ONS publishes those individual price quotes. I used **9.6 million of them, from 6,675 shops, Aug 2019 – Dec 2025**, to answer the questions a pricing team asks:

1. **Price points:** how do shops end their prices, and what does a .99 price do when it has to go up?
2. **Inflation:** when costs rose in 2022, did shops raise prices *more often* or *by more*?
3. **Stickiness:** once a price changes, how long does it last?
4. **Promotions:** how deep are sales, and do prices come back higher afterwards?
5. **Regional pricing:** how much dearer is London, and for what?

**Tools:** SQL (DuckDB) for all the heavy lifting on 9.6M rows, Python (pandas, matplotlib) for the charts and the price-duration analysis.

---

## Key findings

| Question | Answer |
|---|---|
| How did 2022 inflation show up in shop prices? | The share of prices rising each month **nearly doubled, from 5.9% (2021) to 11.4% (2022)**, while the average rise got *smaller* (14.3% → 11.5%) |
| What does a .99 price do when it rises? | **58% land on another .99**, and those rises are lumpier: under £5, a .99→.99 rise is a median **29%**, against 8% for other rises |
| How long does a price last? | Median **4 months** at chains, **7 months** at independents |
| When do prices rise? | **April**: 8.6% of prices rise, vs 5.7–6.9% in other months |
| How deep are sales? | Median **22% off**; "20% off" is the single most common discount |
| Do prices come back higher after a sale? | No more often than without a sale (13% vs 12%), but they come back **lower 3× as often** (16% vs 5%) |
| How much dearer is London? | The median item is **10% dearer**; clothing +25%, food +5%, alcohol & tobacco +3% |

---

## 1. Price points: chains use "£199" on big tickets, independents round to the pound

![Price endings](reports/1_price_endings.png)

- **Under £5**, charm pricing is rare: two thirds of prices end in "other" pence (£1.25, £2.35, …), and only 7–11% end in .99 or .95.
- **Over £100**, chains favour **charm pounds** such as £199 or £499 (41% of prices, against 21% at independents). Independents mostly use round pounds (63%).
- **Inflation didn't push shops off charm prices.** The share ending in .99/.95 was 13.9% in 2019 and 14.4% in 2025.

**When a .99 price goes up, the price point shapes the rise.** 58% of rises from a .99 price land on another .99, so the price has to jump a whole rung:

| Old price | Median rise, .99 → .99 | Median rise, all other rises |
|---|---|---|
| Under £5 | **28.9%** | 8.0% |
| £5–£20 | **12.5%** | 6.9% |
| £20–£100 | **11.4%** | 9.0% |
| £100+ | **9.2%** | 7.4% |

> **Pricing takeaway:** a .99 price ladder forces big, visible jumps on cheap items. Intermediate rungs (.49, .79) give a team smaller steps when costs rise.

## 2. Inflation came through as *more* price rises, not *bigger* ones

![Frequency vs inflation](reports/2_frequency_vs_inflation.png)

Only "regular" price changes count here: same product, same shop, consecutive months, with no sale or product swap on either side. That's 5.4 million month-to-month comparisons.

![Frequency vs size](reports/3_frequency_vs_size.png)

- The share of prices rising in a month went from **5.9% in 2021 to 11.4% in 2022**, and the line tracks CPI inflation closely.
- The average size of a rise went **down**, from 14.3% to 11.5%. Breaking down the change in the average monthly price movement, **all of it came from rises becoming more frequent**; smaller rises partly offset that.
- **Chains reacted faster.** In 2022, 12.0% of chain prices rose each month, against 7.9% at independents.
- **April is repricing month.** 8.6% of regular prices rise in April, against 5.7–6.9% in other months (2021, 2023–25). December to January can't be measured, because ONS resets its reference prices every January.

> **Pricing takeaway:** watch how *often* competitors reprice, not just by how much. The share of prices moving is an early, cheap signal that the market is shifting.

## 3. Stickiness: a price that has just changed is the likeliest to change again

![Price stickiness](reports/4_price_stickiness.png)

- In the month after a change, there's a **25% chance a chain price changes again**, against 19% at independents. By month 6 that's 11% and 7%.
- **Median price duration: 4 months at chains, 7 at independents** (2019–2024).
- The bumps at 4 and 8 months suggest some retailers review prices on a fixed cycle.
- **Most often repriced items** (share of months with a change, 2023–25): heating oil 97%, a hotel night 76%, printers 59%, strawberries 51%, fridge-freezers 42%. **Least often:** tradespeople's hourly rates (plumbers, electricians, carpenters) change in under 1% of months.

## 4. Promotions: round-number discounts, and no "sale then hike"

![Promotions](reports/5_promotions.png)

- **Sales are 6–9% of prices** in any month (7.2% in 2025).
- **Median discount: 22%**, with half of sales between 15% and 32% off. Discounts bunch at round figures: 20% off is the most common (14% of sales), then 25%, 50% and 33%.
- I followed **89,024 one-month sales**: regular price, then on sale, then off sale.
  - 72% went back to the same price.
  - 13% came back **higher**, about the same as the 12% of prices that rise over any two months with no sale. So there's no sign of shops hiking prices behind a promotion.
  - 16% came back **lower**, more than 3× the 5% no-sale rate. A sale is often the first step of a permanent markdown.

> **Pricing takeaway:** judge a promotion against a no-promotion benchmark. Without one, ordinary price drift gets mistaken for a promotion effect.

## 5. Regional pricing: London costs more, least where prices are set nationally

![Regional pricing](reports/6_regional_pricing.png)

- For the same ONS item in 2025, the median **London price is 10% above the UK average**, and **84% of 604 items** cost more in London. The North West is the cheapest region (−5.6%).
- The gap is smallest where chains set **national prices**: alcohol & tobacco +3%, food +5%. It's largest for **clothing (+25%)** and **furniture & household goods (+19%)**, and services such as restaurants (+13%) and personal care (+13%) sit in between.
- **Caveat:** an ONS "item" is a description (for example "men's jeans"), not one product. Part of London's premium is London shops stocking pricier versions, especially in clothing and furniture.

---

## Method

| Step | Detail |
|---|---|
| Data | ONS "Consumer price inflation item indices and price quotes": monthly shop-level price quotes, Aug 2019 – Dec 2025. **70 months**; ONS doesn't publish Jan–Jul 2019, Jan–May 2020, Jul 2020 or Apr 2025 on this page |
| Cleaning | Files changed layout in 2025 (ITEM_ID → CS_ID era), so they're read with `union_by_name` and harmonised in [`sql/01_clean_quotes.sql`](sql/01_clean_quotes.sql). Quotes ONS excluded, and zero prices, are dropped |
| Following a product | Within a year, a quote line = item + shop + region + stratum + base price. Lines that aren't unique on that key (under 1%) are dropped. ONS resets base prices each January, so December → January can't be linked |
| Regular change | Same quote line in consecutive months, no sale (S/R flags) and no product replacement (C/N/W) or missing price (T/M), price moved by ≥1p ([`sql/02_transitions.sql`](sql/02_transitions.sql)) |
| Frequency vs size | Average monthly log change = share rising × average rise − share falling × average fall. Holding 2021 sizes fixed and using 2022 frequencies shows how much came from frequency |
| Price duration | Spells start at an observed change and end at the next change. A sale, replacement or gap ends observation; spells with no observed start are dropped |
| Shop type | ONS recoded shop type for unstratified items from Feb 2025, so all chain vs independent comparisons use 2019–2024 |
| Regional | Each 2025 price vs the average log price of the same item that month across 12 regions (items in ≥10 regions; catalogue collections excluded), median across items |

## Limitations

- **No sales volumes.** ONS quotes are prices only, so every share here is a share of *prices*, not of revenue.
- **Groceries leave the data in 2026.** ONS moved them to scanner data, so this study stops at Dec 2025.
- **Price duration within a year only.** Because of the January reset, durations over about 10 months can't be observed, so durations at the long end are understated.
- **Regional comparisons** compare item descriptions, not identical products (see section 5).

## Run it yourself

```bash
pip install -r requirements.txt
# 1. Download the monthly CSVs (upload-pricequotesYYYYMM.csv) from
#    https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/consumerpriceindicescpiandretailpricesindexrpiitemindicesandpricequotes
#    into one folder. Optional: the CPI classification framework CSVs into <folder>/fw/ (for category names)
#    and CPI annual rate D7G7 as <folder>/cpi_d7g7.csv:
#    https://www.ons.gov.uk/generator?format=csv&uri=/economy/inflationandpriceindices/timeseries/d7g7/mm23
# 2. Run (about 20 seconds on a laptop):
python run.py --data path/to/folder
```

Raw data isn't committed. Every chart and table in `reports/` is rebuilt by `run.py`, and the headline numbers are in [`reports/summary.json`](reports/summary.json).

```
├── run.py                       # orchestrates the SQL, price-duration analysis and charts
├── sql/
│   ├── 01_clean_quotes.sql      # load and harmonise 70 monthly files
│   ├── 02_transitions.sql       # follow each product month to month, classify each change
│   ├── 03_price_points.sql      # price endings, .99 behaviour on price rises
│   ├── 04_change_dynamics.sql   # frequency and size of price changes, repricing calendar
│   ├── 05_promotions.sql        # sale depth, post-sale prices, no-sale benchmark
│   └── 06_regional.sql          # same-item price differences by region
└── reports/                     # charts (PNG), result tables (CSV), summary.json
```

*Source: Office for National Statistics, licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).*
