"""UK retail pricing dynamics, 2019-2025, from ONS shop-level price quotes.

Usage:
    python run.py --data path/to/folder_with_price_quote_csvs

The folder must hold the monthly ONS files (upload-pricequotesYYYYMM*.csv). Optional extras in the
same folder: fw/*.csv (ONS CPI classification frameworks, for category names) and cpi_d7g7.csv
(ONS CPI annual rate). See README for download links.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
SQL = HERE / "sql"
OUT = HERE / "reports"

NAVY, ORANGE, TEAL, GREY, RED = "#1B365D", "#E87722", "#2A9D8F", "#8A8F98", "#C0392B"
plt.rcParams.update({
    "figure.dpi": 130, "savefig.dpi": 130, "font.size": 10, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25,
})

DIVISIONS = {
    1: "Food & soft drinks", 2: "Alcohol & tobacco", 3: "Clothing & footwear",
    4: "Housing services", 5: "Furniture & household", 6: "Health", 7: "Transport",
    8: "Communication", 9: "Recreation & culture", 10: "Education",
    11: "Restaurants & hotels", 12: "Personal care & misc",
}
# Chart titles state each chart's finding; they were written after reading the results.
TITLE_ENDINGS = "Big-ticket chains price to £x99; independents round to the pound (2019-2024)"
TITLE_FREQ = "In 2022 retailers raised prices more often, in step with inflation"
TITLE_SIZE = "Inflation showed up as more price rises, not bigger ones"
TITLE_HAZARD = "A price that has just changed is the likeliest to change again"
TITLE_REGION = "London is dearer for the same ONS item, least so where prices are set nationally"

REGIONS = {2: "London", 3: "South East", 4: "South West", 5: "East Anglia", 6: "East Midlands",
           7: "West Midlands", 8: "Yorkshire & Humber", 9: "North West", 10: "North",
           11: "Wales", 12: "Scotland", 13: "Northern Ireland"}


def run_sql(con: duckdb.DuckDBPyConnection, name: str, **fmt) -> None:
    text = (SQL / name).read_text(encoding="utf-8")
    for k, v in fmt.items():
        text = text.replace("{" + k + "}", v)
    con.execute(text)


def month_files(data: Path) -> list[str]:
    """One file per month (some months were republished with a suffix such as v1)."""
    by_month: dict[str, str] = {}
    for f in sorted(glob.glob(str(data / "upload-pricequotes*.csv"))):
        m = re.search(r"pricequotes(\d{6})", os.path.basename(f))
        if m and "201901" <= m.group(1) <= "202512":
            by_month[m.group(1)] = f
    return [by_month[k].replace("\\", "/") for k in sorted(by_month)]


def item_divisions(data: Path) -> pd.DataFrame:
    """item_id -> COICOP division, from whichever ONS classification files are present."""
    rows = []
    for f in glob.glob(str(data / "fw" / "*.csv")) + glob.glob(str(data / "items*.csv")):
        try:
            df = pd.read_csv(f)
        except Exception:
            continue
        df.columns = [c.strip().lower() for c in df.columns]
        if {"item_id", "coicop4_id"} <= set(df.columns):
            df = df[["item_id", "coicop4_id"] + (["start_date"] if "start_date" in df else [])].copy()
            df["src"] = f
            rows.append(df)
    if not rows:
        return pd.DataFrame(columns=["item_id", "division"])
    m = pd.concat(rows, ignore_index=True)
    m["item_id"] = pd.to_numeric(m["item_id"], errors="coerce")
    m["coicop4_id"] = pd.to_numeric(m["coicop4_id"], errors="coerce")
    m = m.dropna(subset=["item_id", "coicop4_id"])
    m["start_date"] = pd.to_numeric(m.get("start_date", 0), errors="coerce").fillna(0)
    m = m.sort_values("start_date").drop_duplicates("item_id", keep="last")
    m["division"] = (m["coicop4_id"] // 10000).astype(int)
    return m[["item_id", "division"]].astype(int)


def load_cpi(data: Path) -> pd.Series | None:
    f = data / "cpi_d7g7.csv"
    if not f.exists():
        return None
    raw = pd.read_csv(f, header=None, names=["period", "value"])
    raw = raw[raw["period"].astype(str).str.match(r"^\d{4} [A-Z]{3}$")]
    idx = pd.to_datetime(raw["period"], format="%Y %b")
    return pd.Series(raw["value"].astype(float).values, index=idx).sort_index()


def hazard_table(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Probability a regular price changes, by months since its last change.

    A spell starts at an observed regular price change; anything that interrupts the regular sequence
    (sale, replacement, missing month) ends observation. Spells with no observed start are dropped.
    """
    t = con.execute("""
        SELECT qkey, month_id, shop_type,
               CASE WHEN kind <> 'regular' THEN 'break'
                    WHEN abs(price - prev_price) >= 0.005 THEN 'chg' ELSE 'same' END AS status
        FROM transitions
        WHERE yr <= 2024          -- shop type recoded from Feb 2025
        ORDER BY qkey, month_id
    """).df()
    new_seg = (t["qkey"] != t["qkey"].shift()) | (t["month_id"] != t["month_id"].shift() + 1) \
        | (t["status"] == "break") | (t["status"].shift() == "break")
    t["seg"] = new_seg.cumsum()
    t = t[t["status"] != "break"].copy()
    t["chg"] = (t["status"] == "chg").astype(int)
    t["spell"] = t.groupby("seg")["chg"].cumsum() - t["chg"]
    t = t[t["spell"] > 0].copy()                       # left-censored rows dropped
    t["age"] = t.groupby(["seg", "spell"]).cumcount() + 1
    out = (t.groupby(["shop_type", "age"])["chg"].agg(["mean", "size"]).reset_index())
    allshops = t.groupby("age")["chg"].agg(["mean", "size"]).reset_index()
    allshops["shop_type"] = 0
    return pd.concat([out, allshops], ignore_index=True)


def survival_median(h: pd.Series) -> float:
    s = np.cumprod(1 - h.values)
    below = np.where(s <= 0.5)[0]
    return float(below[0] + 1) if len(below) else float("nan")


def pct(x: float, nd: int = 0) -> str:
    return f"{100 * x:.{nd}f}%"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--db", default=":memory:")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    files = month_files(args.data)
    print(f"{len(files)} monthly files: {files[0][-10:-4]} .. {files[-1][-10:-4]}")
    con = duckdb.connect(args.db)
    con.execute("SET preserve_insertion_order = false")

    run_sql(con, "01_clean_quotes.sql", files="[" + ", ".join(f"'{f}'" for f in files) + "]")
    run_sql(con, "02_transitions.sql")
    run_sql(con, "03_price_points.sql")
    run_sql(con, "04_change_dynamics.sql")
    run_sql(con, "05_promotions.sql")
    run_sql(con, "06_regional.sql")

    div = item_divisions(args.data)
    con.register("item_div", div)

    R: dict = {}
    s = con.execute("""SELECT count(*), count(DISTINCT month_id), count(DISTINCT item_id),
                              count(DISTINCT shop_code), sum(usable::INT) FROM quotes""").fetchall()[0]
    R["quotes"], R["months"], R["items"], R["shops"], R["usable"] = map(int, s)
    R["months_list_ok"] = R["months"] == len(files)
    t = con.execute("SELECT count(*), sum((kind='regular')::INT) FROM transitions").fetchall()[0]
    R["pairs"], R["regular_pairs"] = map(int, t)
    R["div_coverage"] = float(con.execute(
        "SELECT avg((d.division IS NOT NULL)::INT) FROM quotes q LEFT JOIN item_div d USING (item_id)"
    ).fetchall()[0][0])
    print(json.dumps(R, indent=1))

    # ---------- 1. price points ----------
    ebs = con.table("endings_by_shop_type").df()
    eby = con.table("endings_by_year").df()
    cpi_ = con.table("charm_price_increases").df()
    rse = con.table("rise_size_by_ending").df()
    ebs.to_csv(OUT / "endings_by_shop_type.csv", index=False)
    eby.to_csv(OUT / "endings_by_year.csv", index=False)
    cpi_.to_csv(OUT / "charm_price_increases.csv", index=False)
    rse.to_csv(OUT / "rise_size_by_ending.csv", index=False)

    ENDINGS = ["Charm pence (.99/.95)", "Charm pounds (£9, £49, £199)", "Round pounds (£10, £25)",
               "Half pound (.50)", "Other pence"]
    ECOL = [ORANGE, "#F4B183", NAVY, "#7A93B8", "#D5D8DC"]
    piv = ebs.pivot_table(index=["band", "shop_group"], columns="ending", values="share", fill_value=0)
    piv = piv.reindex(columns=ENDINGS, fill_value=0)
    R["endings_by_band"] = {f"{b} | {g}": row.round(4).to_dict() for (b, g), row in piv.iterrows()}
    R["endings_by_year"] = eby.pivot(index="yr", columns="ending", values="share").round(4).to_dict(orient="index")
    was99 = cpi_[cpi_["before"] == "was .99"].set_index("after")
    R["charm_increases"] = cpi_.round(4).to_dict(orient="records")
    R["charm_up_still_99"] = float(was99.loc["still .99", "share"])
    R["rise_size_by_ending"] = rse.round(4).to_dict(orient="records")

    fig, ax = plt.subplots(figsize=(10, 4.8))
    labels = [f"{b[3:]}  ·  {'Chains' if g.startswith('Chains') else 'Independents'}" for b, g in piv.index]
    left = np.zeros(len(piv))
    for e, col in zip(ENDINGS, ECOL):
        v = piv[e].values
        ax.barh(range(len(piv)), v, left=left, color=col, label=e, edgecolor="white")
        for y, (l, w_) in enumerate(zip(left, v)):
            if w_ >= 0.06:
                ax.text(l + w_ / 2, y, pct(w_), ha="center", va="center", fontsize=8,
                        color="white" if col in (NAVY, ORANGE) else "black")
        left += v
    ax.set_yticks(range(len(piv)), labels)
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1))
    ax.set_xlim(0, 1)
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.45, -0.08), fontsize=8)
    ax.set_title(TITLE_ENDINGS)
    ax.grid(False)
    fig.tight_layout(); fig.savefig(OUT / "1_price_endings.png"); plt.close(fig)

    # ---------- 2 & 3. frequency vs size ----------
    dm = con.table("dynamics_monthly").df()
    dy = con.table("dynamics_yearly").df()
    dst = con.table("dynamics_by_shop_type").df()
    itf = con.table("item_frequency").df()
    dm.to_csv(OUT / "dynamics_monthly.csv", index=False)
    dy.to_csv(OUT / "dynamics_yearly.csv", index=False)
    dst.to_csv(OUT / "dynamics_by_shop_type.csv", index=False)
    itf.to_csv(OUT / "item_frequency.csv", index=False)
    R["yearly"] = dy.round(5).to_dict(orient="records")
    R["by_shop_type"] = dst.round(5).to_dict(orient="records")

    # how much of the 2021 -> peak change in avg monthly inflation came from frequency vs size
    base = dy.set_index("yr").loc[2021]          # first full year in the data
    peak_yr = int(dy.loc[dy["avg_dlog"].idxmax(), "yr"])
    peak = dy.set_index("yr").loc[peak_yr]
    net = lambda fu, ru, fd, rd: fu * ru - fd * rd
    total = net(peak.freq_up, peak.avg_rise, peak.freq_down, peak.avg_fall) - \
        net(base.freq_up, base.avg_rise, base.freq_down, base.avg_fall)
    freq_only = net(peak.freq_up, base.avg_rise, peak.freq_down, base.avg_fall) - \
        net(base.freq_up, base.avg_rise, base.freq_down, base.avg_fall)
    R["peak_year"] = peak_yr
    R["freq_share_of_rise"] = float(freq_only / total)
    cal = con.table("rises_by_calendar_month").df()
    cal.to_csv(OUT / "rises_by_calendar_month.csv", index=False)
    R["calendar"] = cal.round(4).to_dict(orient="records")

    dm["date"] = pd.to_datetime(dm["month_id"].astype(str), format="%Y%m")
    cpi = load_cpi(args.data)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for yr_, g in dm.groupby("yr"):
        ax.plot(g["date"], g["freq_up"], color=RED, lw=1.8, label="Share of prices rising" if yr_ == 2019 else None)
        ax.plot(g["date"], g["freq_down"], color=TEAL, lw=1.8, label="Share of prices falling" if yr_ == 2019 else None)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.set_ylabel("Share of regular prices, per month")
    if cpi is not None:
        ax2 = ax.twinx()
        c = cpi["2019-01-01":"2025-12-31"]
        ax2.plot(c.index, c.values, color=GREY, lw=1.4, ls="--", label="CPI annual rate (right)")
        ax2.set_ylabel("CPI inflation, % a year", color=GREY)
        ax2.grid(False); ax2.spines["right"].set_visible(True)
        h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left")
    else:
        ax.legend(frameon=False, loc="upper left")
    ax.set_title(TITLE_FREQ)
    fig.tight_layout(); fig.savefig(OUT / "2_frequency_vs_inflation.png"); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].bar(dy["yr"], dy["freq_up"], color=RED)
    for x, v in zip(dy["yr"], dy["freq_up"]):
        axes[0].text(x, v + 0.002, pct(v, 1), ha="center", fontsize=8)
    axes[0].set_title("How OFTEN prices rise (per month)")
    axes[0].yaxis.set_major_locator(mtick.MultipleLocator(0.02))
    axes[0].yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    axes[1].bar(dy["yr"], np.expm1(dy["avg_rise"]), color=NAVY)
    for x, v in zip(dy["yr"], np.expm1(dy["avg_rise"])):
        axes[1].text(x, v + 0.002, pct(v, 1), ha="center", fontsize=8)
    axes[1].set_title("How BIG the average rise is")
    axes[1].yaxis.set_major_locator(mtick.MultipleLocator(0.05))
    axes[1].yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    for a in axes:
        a.set_xticks(dy["yr"])
    fig.text(0.01, 0.01, "2019 covers Aug-Dec and 2020 Jun-Dec only (months ONS publishes).", fontsize=8, color=GREY)
    fig.suptitle(TITLE_SIZE, fontweight="bold")
    fig.tight_layout(); fig.savefig(OUT / "3_frequency_vs_size.png"); plt.close(fig)

    # ---------- 4. price stickiness ----------
    hz = hazard_table(con)
    hz.to_csv(OUT / "price_change_hazard.csv", index=False)
    hz = hz[hz["age"] <= 10]
    R["hazard"] = {}
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for st, lab, col in [(1, "Chains", NAVY), (2, "Independents", ORANGE), (0, "All shops", GREY)]:
        g = hz[hz["shop_type"] == st].sort_values("age")
        if g.empty:
            continue
        ax.plot(g["age"], g["mean"], marker="o", color=col, lw=2 if st else 1.2,
                ls="-" if st else "--", label=lab)
        R["hazard"][lab] = {"age1": float(g["mean"].iloc[0]),
                            "age6": float(g.loc[g["age"] == 6, "mean"].iloc[0]) if (g["age"] == 6).any() else None,
                            "median_months": survival_median(g["mean"])}
    ax.set_xlabel("Months since the price last changed")
    ax.set_ylabel("Chance it changes this month")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.set_xticks(range(1, 11))
    ax.legend(frameon=False)
    ax.set_title(TITLE_HAZARD)
    fig.tight_layout(); fig.savefig(OUT / "4_price_stickiness.png"); plt.close(fig)

    # ---------- 5. promotions ----------
    inc = con.table("sale_incidence_yearly").df()
    dep = con.table("sale_depth").df()
    post = con.table("post_sale_price").df()
    bm = con.table("two_month_benchmark").df().iloc[0]
    bench, bench_low = float(bm["share_higher_after_2m"]), float(bm["share_lower_after_2m"])
    inc.to_csv(OUT / "sale_incidence_yearly.csv", index=False)
    post.to_csv(OUT / "post_sale_price.csv", index=False)
    R["sale_share_by_year"] = inc.set_index("yr")["share_on_sale"].round(4).to_dict()
    R["sale_discount_median"] = float(dep["discount"].median())
    R["sale_discount_q"] = dep["discount"].quantile([0.25, 0.75]).round(4).tolist()
    R["sale_discount_modes"] = (dep["discount"].round(2).value_counts(normalize=True).head(5).round(4).to_dict())
    R["post_sale"] = post.set_index("outcome")["share"].round(4).to_dict()
    R["post_sale_n"] = int(post["n"].sum())
    R["post_sale_median_rise"] = float(post["median_rise"].dropna().iloc[0]) if post["median_rise"].notna().any() else None
    R["benchmark_higher_2m"] = bench
    R["benchmark_lower_2m"] = bench_low

    dep_div = dep.merge(div, on="item_id", how="left")
    dep_div["division"] = dep_div["division"].map(DIVISIONS)
    R["sale_discount_by_div"] = dep_div.groupby("division")["discount"].median().round(3).to_dict()

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.2, 1]})
    axes[0].hist(dep["discount"].clip(0, 0.8), bins=np.arange(0, 0.81, 0.02), color=ORANGE, edgecolor="white")
    axes[0].axvline(R["sale_discount_median"], color=NAVY, ls="--")
    axes[0].text(R["sale_discount_median"] + 0.01, axes[0].get_ylim()[1] * 0.9,
                 f"median {pct(R['sale_discount_median'])} off", color=NAVY)
    axes[0].xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    axes[0].set_xlabel("Discount vs the previous regular price")
    axes[0].set_ylabel("Sales")
    axes[0].set_title("Discounts cluster at round numbers")
    o = post.set_index("outcome")["share"].reindex(
        ["Lower than before the sale", "Back to the same price", "Higher than before the sale"]).fillna(0)
    axes[1].barh(o.index, o.values, color=[TEAL, GREY, RED])
    for y, v in enumerate(o.values):
        axes[1].text(v + 0.01, y, pct(v), va="center")
    for y, b in [(2, bench), (0, bench_low)]:
        axes[1].plot([b, b], [y - 0.4, y + 0.4], color=NAVY, ls=":", lw=2)
    axes[1].text(0.55, 1.55, f"dotted = same 2 months\nwith no sale\n({pct(bench)} higher, {pct(bench_low)} lower)",
                 color=NAVY, fontsize=8)
    axes[1].xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    axes[1].set_xlim(0, 1)
    axes[1].set_title("Price after a one-month sale")
    fig.tight_layout(); fig.savefig(OUT / "5_promotions.png"); plt.close(fig)

    # ---------- 6. regional ----------
    rp = con.table("regional_premium").df().merge(div, on="item_id", how="left")
    rp["division"] = rp["division"].map(DIVISIONS)
    rp["region_name"] = rp["region"].map(REGIONS)
    rp = rp[rp["n"] >= 12]                       # at least a year's worth of quotes for the item in the region
    # median across items (each item counts once), so a few odd items cannot drive the result
    region_avg = rp.groupby("region_name")["log_premium"].median().pipe(np.expm1).sort_values()
    london = rp[rp["region"] == 2].dropna(subset=["division"])
    london_div = london.groupby("division")["log_premium"].median().pipe(np.expm1).sort_values()
    R["london_items_n"] = int(len(london))
    R["london_share_items_dearer"] = float((london["log_premium"] > 0).mean())
    ldn_items = london[london["n"] >= 30].copy()
    names = con.execute("SELECT item_id, any_value(item_desc) d FROM quotes WHERE yr=2025 GROUP BY 1").df()
    ldn_items = ldn_items.merge(names, on="item_id")
    ldn_items["premium"] = np.expm1(ldn_items["log_premium"])
    ldn_items.sort_values("premium").to_csv(OUT / "london_premium_by_item.csv", index=False)
    region_avg.rename("premium").to_csv(OUT / "regional_premium.csv")
    london_div.rename("premium").to_csv(OUT / "london_premium_by_division.csv")
    R["region_premium"] = region_avg.round(4).to_dict()
    R["london_by_division"] = london_div.round(4).to_dict()
    R["london_top_items"] = ldn_items.nlargest(6, "premium")[["d", "premium"]].round(3).values.tolist()
    R["london_bottom_items"] = ldn_items.nsmallest(4, "premium")[["d", "premium"]].round(3).values.tolist()

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    cols = [RED if r == "London" else NAVY for r in region_avg.index]
    axes[0].barh(region_avg.index, region_avg.values, color=cols)
    axes[0].axvline(0, color="black", lw=0.8)
    axes[0].xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=1))
    axes[0].set_title("Typical item price vs UK average, 2025")
    axes[0].xaxis.set_major_locator(mtick.MultipleLocator(0.025))
    keep = london_div[london.groupby("division").size().reindex(london_div.index) >= 8]
    R["london_by_division_items"] = london.groupby("division").size().to_dict()
    axes[1].barh(keep.index, keep.values, color=[RED if v > 0.05 else GREY for v in keep.values])
    axes[1].axvline(0, color="black", lw=0.8)
    axes[1].xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    axes[1].set_title("London premium by category")
    axes[1].xaxis.set_major_locator(mtick.MultipleLocator(0.05))
    fig.suptitle(TITLE_REGION, fontweight="bold")
    fig.tight_layout(); fig.savefig(OUT / "6_regional_pricing.png"); plt.close(fig)

    # ---------- summary ----------
    R["item_most_frequent"] = itf.head(5)[["item_desc", "freq_change"]].round(3).values.tolist()
    R["item_least_frequent"] = itf.tail(5)[["item_desc", "freq_change"]].round(3).values.tolist()
    (OUT / "summary.json").write_text(json.dumps(R, indent=1, default=float))
    print(json.dumps({k: v for k, v in R.items() if k not in ("yearly", "by_shop_type")}, indent=1, default=float))


if __name__ == "__main__":
    main()
