#!/usr/bin/env python3
"""Prepare B1, B2, and pre-sliced Visual Analytics CSV tables from data/prepared/.

Uses only Python standard library modules so it runs directly inside the repo's
minimal environment without requiring pandas.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREPARED_DIR = ROOT / "data" / "prepared"
VA_DIR = PREPARED_DIR / "va"

# Raised from 2000 -> 3750 so Brazil (2185.8B), Russian Federation (2186.5B),
# Italy (2383.4B), France (3160.4B), and UK (3695.5B) do not collide on Plot 4.
SCATTER_GDP_LABEL_CUTOFF = 3750.0


def _flt(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    return float(val)


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames is not None
        return list(reader.fieldnames), list(reader)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fieldnames})


def recovery_band(value: float | None) -> str:
    """Classify Recovery_Index into the 5 Map 7c bands; keep missing blank."""
    if value is None:
        return ""
    if value < 90.0:
        return "1 Below 90"
    if value < 100.0:
        return "2 90 to under 100"
    if value < 110.0:
        return "3 100 to under 110"
    if value < 125.0:
        return "4 110 to under 125"
    return "5 125 or more"


def growth_change_band(value: float | None) -> str:
    """Classify 2020-to-2024 Growth_Change into 5 balanced bands for Map 7d."""
    if value is None:
        return ""
    if value < 0.0:
        return "1 Below 0 (worsened)"
    if value < 5.0:
        return "2 0 to under 5"
    if value < 10.0:
        return "3 5 to under 10"
    if value < 15.0:
        return "4 10 to under 15"
    return "5 15 or more"


def scatter_label(row: dict[str, str], gdp_cutoff: float = SCATTER_GDP_LABEL_CUTOFF) -> str:
    """Return Country_Name for extreme size or growth outliers, else blank."""
    gdp = _flt(row.get("GDP_Billions"))
    growth = _flt(row.get("GDP_Growth_Pct"))
    if (gdp is not None and gdp >= gdp_cutoff) or (growth is not None and (growth > 15.0 or growth < -10.0)):
        return row["Country_Name"]
    return ""


def build_all() -> dict[str, int]:
    """Generate B1, B2, and VA-ready tables; return row counts by output name."""
    counts: dict[str, int] = {}

    country_cols, country_rows = _read_csv(PREPARED_DIR / "gdp_country.csv")
    _, reg_rows = _read_csv(PREPARED_DIR / "gdp_region_median.csv")
    rec_cols, rec_rows = _read_csv(PREPARED_DIR / "gdp_recovery.csv")

    # --- B1: gdp_country_matched.csv ---
    years_present: dict[str, set[int]] = defaultdict(set)
    for r in country_rows:
        y = int(r["Year"])
        if y in (2020, 2024) and _flt(r["GDP_Growth_Pct"]) is not None:
            years_present[r["Country_Code"]].add(y)

    matched_codes = {code for code, yrs in years_present.items() if len(yrs) == 2}
    matched_rows: list[dict[str, object]] = []
    for r in country_rows:
        out = dict(r)
        out["Matched_2020_2024"] = "Yes" if r["Country_Code"] in matched_codes else "No"
        matched_rows.append(out)
    _write_csv(PREPARED_DIR / "gdp_country_matched.csv", country_cols + ["Matched_2020_2024"], matched_rows)
    counts["gdp_country_matched.csv"] = len(matched_rows)

    # --- B2: gdp_growth_change.csv (+ Growth_Change_Band) ---
    by_year_code: dict[tuple[int, str], dict[str, str]] = {
        (int(r["Year"]), r["Country_Code"]): r for r in country_rows
    }
    gc_rows: list[dict[str, object]] = []
    for code in sorted({r["Country_Code"] for r in country_rows}):
        r20 = by_year_code.get((2020, code))
        r24 = by_year_code.get((2024, code))
        if not r20 or not r24:
            continue
        g20 = _flt(r20["GDP_Growth_Pct"])
        g24 = _flt(r24["GDP_Growth_Pct"])
        if g20 is None or g24 is None:
            continue
        diff = g24 - g20
        gc_rows.append(
            {
                "Country_Name": r20["Country_Name"],
                "Country_Code": code,
                "Region": r20["Region"],
                "Growth_2020": g20,
                "Growth_2024": g24,
                "Growth_Change": diff,
                "Growth_Change_Band": growth_change_band(diff),
            }
        )
    _write_csv(
        PREPARED_DIR / "gdp_growth_change.csv",
        ["Country_Name", "Country_Code", "Region", "Growth_2020", "Growth_2024", "Growth_Change", "Growth_Change_Band"],
        gc_rows,
    )
    counts["gdp_growth_change.csv"] = len(gc_rows)

    # --- VA pre-filtered / pre-ranked slices ---
    c_20_24 = [r for r in country_rows if r["Year"] in ("2020", "2024")]
    _write_csv(VA_DIR / "va_gdp_country_2020_2024.csv", country_cols, c_20_24)
    counts["va_gdp_country_2020_2024.csv"] = len(c_20_24)

    m_20_24 = [r for r in matched_rows if r["Year"] in ("2020", "2024") and r["Matched_2020_2024"] == "Yes"]
    _write_csv(VA_DIR / "va_gdp_country_matched_2020_2024.csv", country_cols + ["Matched_2020_2024"], m_20_24)
    counts["va_gdp_country_matched_2020_2024.csv"] = len(m_20_24)

    r20_valid = [r for r in country_rows if r["Year"] == "2020" and _flt(r["GDP_Growth_Pct"]) is not None]
    r20_bot10 = sorted(r20_valid, key=lambda x: float(x["GDP_Growth_Pct"]))[:10]
    _write_csv(VA_DIR / "va_gdp_2020_bottom10.csv", country_cols, r20_bot10)
    counts["va_gdp_2020_bottom10.csv"] = len(r20_bot10)

    r24_valid = [r for r in country_rows if r["Year"] == "2024" and _flt(r["GDP_Growth_Pct"]) is not None]
    r24_top10 = sorted(r24_valid, key=lambda x: float(x["GDP_Growth_Pct"]), reverse=True)[:10]
    _write_csv(VA_DIR / "va_gdp_2024_top10.csv", country_cols, r24_top10)
    counts["va_gdp_2024_top10.csv"] = len(r24_top10)

    reg_20_24 = [r for r in reg_rows if r["Year"] in ("2020", "2024")]
    _write_csv(
        VA_DIR / "va_gdp_region_median_2020_2024.csv",
        ["Region", "Year", "Median_GDP_Growth_Pct", "Median_GDP_Per_Capita_Growth_Pct", "Observed_Country_Count"],
        reg_20_24,
    )
    counts["va_gdp_region_median_2020_2024.csv"] = len(reg_20_24)

    reg_by_key = {(r["Region"], r["Year"]): r for r in reg_20_24}
    reg_wide = []
    for region in sorted({r["Region"] for r in reg_20_24}):
        reg_wide.append(
            {
                "Region": region,
                "Median_2020": reg_by_key[(region, "2020")]["Median_GDP_Growth_Pct"],
                "Median_2024": reg_by_key[(region, "2024")]["Median_GDP_Growth_Pct"],
                "Observed_2020": reg_by_key[(region, "2020")]["Observed_Country_Count"],
                "Observed_2024": reg_by_key[(region, "2024")]["Observed_Country_Count"],
            }
        )
    _write_csv(
        VA_DIR / "va_gdp_region_median_wide.csv",
        ["Region", "Median_2020", "Median_2024", "Observed_2020", "Observed_2024"],
        reg_wide,
    )
    counts["va_gdp_region_median_wide.csv"] = len(reg_wide)

    c24_enriched: list[dict[str, object]] = []
    c24_cols = country_cols + ["Recovery_Band", "Label_Country"]
    for r in country_rows:
        if r["Year"] != "2024":
            continue
        out = dict(r)
        out["Recovery_Band"] = recovery_band(_flt(r["Recovery_Index"]))
        out["Label_Country"] = scatter_label(r)
        c24_enriched.append(out)
    _write_csv(VA_DIR / "va_gdp_country_2024.csv", c24_cols, c24_enriched)
    counts["va_gdp_country_2024.csv"] = len(c24_enriched)

    c24_scatter = [
        r for r in c24_enriched
        if (_flt(str(r["GDP_Billions"])) or 0.0) > 0.0 and _flt(str(r["GDP_Growth_Pct"])) is not None
    ]
    _write_csv(VA_DIR / "va_gdp_country_2024_scatter.csv", c24_cols, c24_scatter)
    counts["va_gdp_country_2024_scatter.csv"] = len(c24_scatter)

    c24_rec = [r for r in c24_enriched if _flt(str(r["Recovery_Index"])) is not None]
    _write_csv(VA_DIR / "va_gdp_country_2024_recovery.csv", c24_cols, c24_rec)
    counts["va_gdp_country_2024_recovery.csv"] = len(c24_rec)

    r24_gdp_top10 = sorted(
        [r for r in c24_enriched if _flt(str(r["GDP_Billions"])) is not None],
        key=lambda x: float(str(x["GDP_Billions"])),
        reverse=True,
    )[:10]
    _write_csv(VA_DIR / "va_gdp_2024_top10_gdp.csv", c24_cols, r24_gdp_top10)
    counts["va_gdp_2024_top10_gdp.csv"] = len(r24_gdp_top10)

    # Recovery wide tables (Plot 5 & Slippage check)
    rec_lookup = {(r["Country_Name"], r["Year"]): r["Recovery_Index"] for r in rec_rows}
    rec_years = sorted({r["Year"] for r in rec_rows})
    focus_rows = [
        {
            "Year": y,
            "World": rec_lookup.get(("World", y), ""),
            "United_States": rec_lookup.get(("United States", y), ""),
            "China": rec_lookup.get(("China", y), ""),
            "Germany": rec_lookup.get(("Germany", y), ""),
        }
        for y in rec_years
    ]
    _write_csv(
        VA_DIR / "va_gdp_recovery_focus_wide.csv",
        ["Year", "World", "United_States", "China", "Germany"],
        focus_rows,
    )
    counts["va_gdp_recovery_focus_wide.csv"] = len(focus_rows)

    slip_rows = [
        {
            "Year": y,
            "Finland": rec_lookup.get(("Finland", y), ""),
            "Timor_Leste": rec_lookup.get(("Timor-Leste", y), ""),
        }
        for y in rec_years
    ]
    _write_csv(VA_DIR / "va_gdp_recovery_slippage_wide.csv", ["Year", "Finland", "Timor_Leste"], slip_rows)
    counts["va_gdp_recovery_slippage_wide.csv"] = len(slip_rows)

    rec_2024 = sorted(
        [r for r in rec_rows if r["Year"] == "2024" and r["Region"] != "World" and _flt(r["Recovery_Index"]) is not None],
        key=lambda x: float(x["Recovery_Index"]),
        reverse=True,
    )
    _write_csv(VA_DIR / "va_gdp_recovery_2024.csv", rec_cols, rec_2024)
    counts["va_gdp_recovery_2024.csv"] = len(rec_2024)

    _write_csv(VA_DIR / "va_gdp_recovery_top15.csv", rec_cols, rec_2024[:15])
    counts["va_gdp_recovery_top15.csv"] = min(15, len(rec_2024))

    rec_bot15 = list(reversed(rec_2024[-15:]))
    _write_csv(VA_DIR / "va_gdp_recovery_bottom15.csv", rec_cols, rec_bot15)
    counts["va_gdp_recovery_bottom15.csv"] = len(rec_bot15)

    rec_below = sorted(
        [r for r in rec_2024 if float(r["Recovery_Index"]) < 100.0],
        key=lambda x: float(x["Recovery_Index"]),
    )
    _write_csv(VA_DIR / "va_gdp_recovery_below100.csv", rec_cols, rec_below)
    counts["va_gdp_recovery_below100.csv"] = len(rec_below)

    return counts


if __name__ == "__main__":
    summary = build_all()
    for name, count in summary.items():
        print(f"{name}: {count} rows")
