# /// script
# dependencies = [
#     "pandas>=2.0.0",
#     "numpy>=1.24.0",
# ]
# ///
"""
prepare_data.py

Section 1: Data Preparation for World Bank Economic Growth Project.
Transforms raw World Bank indicator ZIP archives into analysis-ready CSVs
for SAS Visual Analytics / Tableau.

Outputs in data/prepared/:
  1. gdp_country.csv       - 217 countries x 25 years (2000-2024)
  2. gdp_world.csv         - World aggregate (WLD) x 25 years
  3. gdp_region_median.csv - Region medians and observed country counts (Plot 3)
  4. gdp_recovery.csv      - 2019-2024 recovery indices relative to 2019=100 (Plot 5)
  5. gdp_missing.csv       - Missing data counts/percentages with denominator 217 (Heatmap)
"""

import os
import glob
import zipfile
import pandas as pd
import numpy as np

# Base directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "raw")
OUT_DIR = os.path.join(BASE_DIR, "prepared")

os.makedirs(OUT_DIR, exist_ok=True)

# Indicator code mapping: code -> column name
INDICATOR_MAP = {
    "NY.GDP.MKTP.CD": "GDP_Current_USD",
    "NY.GDP.MKTP.KD.ZG": "GDP_Growth_Pct",
    "NY.GDP.MKTP.KD": "GDP_Constant_2015_USD",
    "NY.GDP.PCAP.KD.ZG": "GDP_Per_Capita_Growth_Pct",
}

YEAR_MIN = 2000
YEAR_MAX = 2024


def read_raw_indicator_data():
    """Step 1: Read and melt raw indicator CSVs from ZIP files, filtering 2000-2024."""
    print("Step 1: Reading and melting raw indicator data from ZIP files...")
    melted_dfs = []
    meta_df = None

    zip_files = sorted(glob.glob(os.path.join(RAW_DIR, "*.zip")))
    if not zip_files:
        raise FileNotFoundError(f"No ZIP files found in {RAW_DIR}")

    for zip_path in zip_files:
        with zipfile.ZipFile(zip_path) as z:
            # Read metadata once
            if meta_df is None:
                meta_names = [n for n in z.namelist() if n.startswith("Metadata_Country")]
                if meta_names:
                    meta_df = pd.read_csv(z.open(meta_names[0]))

            # Find main data CSV (skipping 4 junk header rows)
            data_names = [
                n for n in z.namelist()
                if not n.startswith("Metadata_") and n.endswith(".csv")
            ]
            if not data_names:
                continue

            data_name = data_names[0]
            df = pd.read_csv(z.open(data_name), skiprows=4)

            # Drop unnamed / empty trailing column(s)
            df = df.loc[:, ~df.columns.str.startswith("Unnamed:")]
            if "" in df.columns:
                df = df.drop(columns=[""])

            # Identify indicator
            ind_code = df["Indicator Code"].dropna().iloc[0]
            if ind_code not in INDICATOR_MAP:
                print(f"  Skipping unrecognized indicator: {ind_code}")
                continue

            col_name = INDICATOR_MAP[ind_code]
            print(f"  Processing {ind_code} -> {col_name}")

            id_vars = ["Country Name", "Country Code", "Indicator Name", "Indicator Code"]
            id_vars = [c for c in id_vars if c in df.columns]
            val_vars = [c for c in df.columns if c not in id_vars and c.isdigit()]

            # Melt wide to long
            m = df.melt(
                id_vars=id_vars,
                value_vars=val_vars,
                var_name="Year",
                value_name=col_name
            )

            # Cast Year to int
            m["Year"] = m["Year"].astype(int)

            # Filter to study window 2000-2024 (drops 1960-1999 and 2025)
            m = m[(m["Year"] >= YEAR_MIN) & (m["Year"] <= YEAR_MAX)]

            melted_dfs.append(m[["Country Name", "Country Code", "Year", col_name]])

    return melted_dfs, meta_df


def pivot_indicators(melted_dfs):
    """Step 2: Pivot / merge indicators so each row has all 4 indicators per country-year."""
    print("Step 2: Merging indicators into wide columns per country-year...")
    merged = melted_dfs[0]
    for other in melted_dfs[1:]:
        val_col = other.columns[-1]
        merged = pd.merge(
            merged,
            other[["Country Code", "Year", val_col]],
            on=["Country Code", "Year"],
            how="outer"
        )
    return merged


def process_metadata_and_split(merged_df, meta_df):
    """Steps 3 & 4: Merge metadata, separate WLD, remove 48 aggregates."""
    print("Steps 3 & 4: Merging metadata, separating WLD, and filtering aggregates...")
    meta_clean = meta_df[["Country Code", "Region", "IncomeGroup"]].copy()
    meta_clean.rename(columns={"IncomeGroup": "Income_Group"}, inplace=True)

    # Clean Region whitespace
    meta_clean["Region"] = (
        meta_clean["Region"]
        .astype(str)
        .str.strip()
        .replace({"nan": np.nan, "": np.nan})
    )

    df_full = pd.merge(merged_df, meta_clean, on="Country Code", how="left")

    # WLD table
    df_wld = df_full[df_full["Country Code"] == "WLD"].copy()

    # Country table: non-blank Region and not WLD
    df_country = df_full[
        df_full["Region"].notna() & (df_full["Country Code"] != "WLD")
    ].copy()

    # Identify aggregates (for reporting)
    df_aggregates = df_full[
        df_full["Region"].isna() & (df_full["Country Code"] != "WLD")
    ]
    agg_codes = df_aggregates["Country Code"].unique()
    print(f"  Country economies retained: {df_country['Country Code'].nunique()}")
    print(f"  World aggregate: WLD retained (rows: {len(df_wld)})")
    print(f"  Aggregates excluded: {len(agg_codes)} codes ({', '.join(sorted(agg_codes))})")

    return df_country, df_wld


def compute_derived_columns(df):
    """Step 5: Compute GDP_Billions, Log10_GDP_Billions, Recovery_Index, and Growth_Status."""
    df = df.copy()

    # GDP_Billions: current USD / 1e9
    df["GDP_Billions"] = df["GDP_Current_USD"] / 1e9

    # Log10_GDP_Billions: log10 calculated ONLY for positive GDP values
    df["Log10_GDP_Billions"] = np.where(
        df["GDP_Billions"] > 0,
        np.log10(df["GDP_Billions"]),
        np.nan
    )

    # Recovery_Index: 100 * Real_GDP / Real_GDP_2019
    # Group by Country Code to look up each entity's 2019 constant-price GDP baseline
    base_2019 = df[df["Year"] == 2019].set_index("Country Code")["GDP_Constant_2015_USD"]
    base_2019_map = df["Country Code"].map(base_2019)
    valid_base = base_2019_map > 0
    df["Recovery_Index"] = np.where(
        valid_base,
        100.0 * df["GDP_Constant_2015_USD"] / base_2019_map,
        np.nan
    )

    # Growth_Status: 'Negative' if < 0, 'Positive' if >= 0, blank if missing
    growth_status = pd.Series(index=df.index, dtype=object)
    growth_status[df["GDP_Growth_Pct"] < 0] = "Negative"
    growth_status[df["GDP_Growth_Pct"] >= 0] = "Positive"
    df["Growth_Status"] = growth_status

    return df


def validate_country_table(df_country):
    """Step 6: Validate one row per country and year (no duplicate keys)."""
    print("Step 6: Validating uniqueness of Country_Code x Year...")
    duplicates = df_country.duplicated(subset=["Country Code", "Year"]).sum()
    assert duplicates == 0, f"Validation Failed: {duplicates} duplicate Country_Code x Year rows found!"
    print("  Validation passed: One row per country and year (0 duplicates).")


def write_main_tables(df_country, df_wld):
    """Step 7: Format and export gdp_country.csv and gdp_world.csv."""
    print("Step 7: Exporting gdp_country.csv and gdp_world.csv...")

    # Rename Country Name / Code to standardized underscores
    df_country = df_country.rename(columns={
        "Country Name": "Country_Name",
        "Country Code": "Country_Code",
    })
    df_wld = df_wld.rename(columns={
        "Country Name": "Country_Name",
        "Country Code": "Country_Code",
    })

    country_cols = [
        "Country_Name", "Country_Code", "Region", "Income_Group", "Year",
        "GDP_Current_USD", "GDP_Constant_2015_USD", "GDP_Growth_Pct", "GDP_Per_Capita_Growth_Pct",
        "GDP_Billions", "Log10_GDP_Billions", "Recovery_Index", "Growth_Status"
    ]
    df_country_out = df_country[country_cols].sort_values(by=["Country_Code", "Year"])

    world_cols = [
        "Year",
        "GDP_Current_USD", "GDP_Constant_2015_USD", "GDP_Growth_Pct", "GDP_Per_Capita_Growth_Pct",
        "GDP_Billions", "Log10_GDP_Billions", "Recovery_Index", "Growth_Status"
    ]
    df_world_out = df_wld[world_cols].sort_values(by=["Year"])

    country_path = os.path.join(OUT_DIR, "gdp_country.csv")
    world_path = os.path.join(OUT_DIR, "gdp_world.csv")

    df_country_out.to_csv(country_path, index=False, na_rep="")
    df_world_out.to_csv(world_path, index=False, na_rep="")

    print(f"  Exported {country_path} ({len(df_country_out)} rows, {len(country_cols)} cols)")
    print(f"  Exported {world_path} ({len(df_world_out)} rows, {len(world_cols)} cols)")

    return df_country_out, df_wld


def build_and_write_summary_tables(df_country_out, df_wld_raw):
    """Step 8: Build and write gdp_region_median.csv (Plot 3) and gdp_recovery.csv (Plot 5)."""
    print("Step 8: Building summary tables (regional median and recovery)...")

    # 1. Regional Median Table
    # Group by Region and Year, computing medians and observed country count
    reg_rows = []
    for (region, year), grp in df_country_out.groupby(["Region", "Year"]):
        growth_valid = grp["GDP_Growth_Pct"].dropna()
        pcap_valid = grp["GDP_Per_Capita_Growth_Pct"].dropna()
        reg_rows.append({
            "Region": region,
            "Year": year,
            "Median_GDP_Growth_Pct": growth_valid.median() if not growth_valid.empty else np.nan,
            "Median_GDP_Per_Capita_Growth_Pct": pcap_valid.median() if not pcap_valid.empty else np.nan,
            "Observed_Country_Count": int(len(growth_valid)),
        })

    df_region = pd.DataFrame(reg_rows).sort_values(by=["Region", "Year"])
    region_path = os.path.join(OUT_DIR, "gdp_region_median.csv")
    df_region.to_csv(region_path, index=False, na_rep="")
    print(f"  Exported {region_path} ({len(df_region)} rows)")

    # 2. Recovery Table (2019-2024)
    # Includes countries with valid 2019 baseline plus World aggregate for comparison
    recovery_cols = [
        "Country_Name", "Country_Code", "Region", "Income_Group", "Year", "Recovery_Index"
    ]

    # Filter country table to 2019-2024 where 2019 baseline is non-null
    c_2019_valid = df_country_out[
        (df_country_out["Year"] == 2019) & df_country_out["Recovery_Index"].notna()
    ]["Country_Code"].unique()

    df_rec_country = df_country_out[
        df_country_out["Country_Code"].isin(c_2019_valid) &
        (df_country_out["Year"] >= 2019) &
        (df_country_out["Year"] <= 2024)
    ][recovery_cols].copy()

    # Also prepare World rows for Plot 5
    df_wld_rec = df_wld_raw[
        (df_wld_raw["Year"] >= 2019) & (df_wld_raw["Year"] <= 2024)
    ].copy()
    df_wld_rec["Region"] = "World"
    df_wld_rec["Income_Group"] = ""
    df_wld_rec = df_wld_rec[recovery_cols]

    # Combine: World first, then countries sorted
    df_recovery = pd.concat([df_wld_rec, df_rec_country], ignore_index=True)
    recovery_path = os.path.join(OUT_DIR, "gdp_recovery.csv")
    df_recovery.to_csv(recovery_path, index=False, na_rep="")
    print(f"  Exported {recovery_path} ({len(df_recovery)} rows; {len(c_2019_valid)} countries + World)")


def build_and_write_missing_table(df_country_out):
    """Step 9: Build and write missing data table with denominator 217 (Heatmap)."""
    print("Step 9: Building indicator x year missing data table (denominator = 217)...")
    TOTAL_ECONOMIES = 217

    indicator_columns = [
        ("NY.GDP.MKTP.CD", "GDP_Current_USD"),
        ("NY.GDP.MKTP.KD.ZG", "GDP_Growth_Pct"),
        ("NY.GDP.MKTP.KD", "GDP_Constant_2015_USD"),
        ("NY.GDP.PCAP.KD.ZG", "GDP_Per_Capita_Growth_Pct"),
    ]

    missing_rows = []
    for year in range(YEAR_MIN, YEAR_MAX + 1):
        year_df = df_country_out[df_country_out["Year"] == year]
        for ind_code, col in indicator_columns:
            obs = int(year_df[col].notna().sum())
            missing = TOTAL_ECONOMIES - obs
            pct = round((missing / TOTAL_ECONOMIES) * 100.0, 2)
            missing_rows.append({
                "Indicator_Code": ind_code,
                "Year": year,
                "Missing_Count": missing,
                "Observed_Count": obs,
                "Missing_Pct": pct,
            })

    df_missing = pd.DataFrame(missing_rows).sort_values(by=["Indicator_Code", "Year"])
    missing_path = os.path.join(OUT_DIR, "gdp_missing.csv")
    df_missing.to_csv(missing_path, index=False, na_rep="")
    print(f"  Exported {missing_path} ({len(df_missing)} rows)")


def run_verification_checks(df_country_out, df_wld_raw):
    """Verify calculated values against benchmarks established in the plan."""
    print("\n==========================================")
    print("           VERIFICATION CHECKS            ")
    print("==========================================")

    # 1. Check WLD 2024 values
    wld_2024 = df_wld_raw[df_wld_raw["Year"] == 2024].iloc[0]
    growth_2024 = wld_2024["GDP_Growth_Pct"]
    pcap_growth_2024 = wld_2024["GDP_Per_Capita_Growth_Pct"]
    rec_2024 = wld_2024["Recovery_Index"]

    print(f"1. WLD GDP Growth 2024:           {growth_2024:.4f}%   (Target: ~2.90%)")
    print(f"2. WLD Per Capita Growth 2024:    {pcap_growth_2024:.4f}%   (Target: ~1.91%)")
    print(f"3. WLD Recovery Index 2024:       {rec_2024:.4f}     (Target: ~113.22)")

    # 4. Check 2020 negative growth economies
    c_2020 = df_country_out[df_country_out["Year"] == 2020]
    obs_2020 = c_2020["GDP_Growth_Pct"].notna().sum()
    neg_2020 = (c_2020["GDP_Growth_Pct"] < 0).sum()
    print(f"4. 2020 Negative Growth:          {neg_2020} of {obs_2020} observed (Target: 170 of 210)")

    # 5. Check 2024 negative growth economies
    c_2024 = df_country_out[df_country_out["Year"] == 2024]
    obs_2024 = c_2024["GDP_Growth_Pct"].notna().sum()
    neg_2024 = (c_2024["GDP_Growth_Pct"] < 0).sum()
    print(f"5. 2024 Negative Growth:          {neg_2024} of {obs_2024} observed  (Target: 22 of 200)")

    # 6. Check Pearson correlation in 2024
    valid_corr = c_2024[["Log10_GDP_Billions", "GDP_Growth_Pct"]].dropna()
    corr = valid_corr["Log10_GDP_Billions"].corr(valid_corr["GDP_Growth_Pct"])
    print(f"6. Pearson Correlation 2024:      {corr:.4f} for {len(valid_corr)} economies (Target: ~ -0.07, 199 economies)")

    # 7. Check 2019 Recovery Index = 100.0
    c_2019 = df_country_out[df_country_out["Year"] == 2019]
    valid_rec_2019 = c_2019["Recovery_Index"].dropna()
    all_100 = np.isclose(valid_rec_2019, 100.0).all()
    print(f"7. 2019 Recovery Index == 100.0:  {all_100} (Checked across {len(valid_rec_2019)} economies)")

    # 8. Check total row count in country table
    expected_rows = 217 * 25
    actual_rows = len(df_country_out)
    print(f"8. Country Table Rows:            {actual_rows} (Target: {expected_rows})")

    print("==========================================\n")


def build_and_write_walkthrough_tables(df_country_out):
    """Build B1 (gdp_country_matched.csv) and B2 (gdp_growth_change.csv) tables."""
    print("Step 10: Building matched sample (B1) and growth-change (B2) tables...")

    # B1: Matched sample across 2020 and 2024
    ok = (
        df_country_out[df_country_out["Year"].isin([2020, 2024]) & df_country_out["GDP_Growth_Pct"].notna()]
        .groupby("Country_Code")["Year"]
        .nunique()
    )
    df_matched = df_country_out.copy()
    df_matched["Matched_2020_2024"] = df_matched["Country_Code"].map(ok).eq(2).map({True: "Yes", False: "No"})
    matched_path = os.path.join(OUT_DIR, "gdp_country_matched.csv")
    df_matched.to_csv(matched_path, index=False, na_rep="")
    print(f"  Exported {matched_path} ({len(df_matched)} rows)")

    # B2: Growth change 2020 -> 2024 with balanced bands to prevent outlier washout
    a = df_country_out[df_country_out["Year"] == 2020][
        ["Country_Name", "Country_Code", "Region", "GDP_Growth_Pct"]
    ].rename(columns={"GDP_Growth_Pct": "Growth_2020"})
    b = df_country_out[df_country_out["Year"] == 2024][
        ["Country_Code", "GDP_Growth_Pct"]
    ].rename(columns={"GDP_Growth_Pct": "Growth_2024"})
    m = a.merge(b, on="Country_Code").dropna(subset=["Growth_2020", "Growth_2024"])
    m["Growth_Change"] = m["Growth_2024"] - m["Growth_2020"]

    def _band(val):
        if val < 0:
            return "1 Below 0 (worsened)"
        if val < 5:
            return "2 0 to under 5"
        if val < 10:
            return "3 5 to under 10"
        if val < 15:
            return "4 10 to under 15"
        return "5 15 or more"

    m["Growth_Change_Band"] = m["Growth_Change"].map(_band)
    gc_path = os.path.join(OUT_DIR, "gdp_growth_change.csv")
    m.to_csv(gc_path, index=False, na_rep="")
    print(f"  Exported {gc_path} ({len(m)} rows)")


def main():
    melted_dfs, meta_df = read_raw_indicator_data()
    merged_df = pivot_indicators(melted_dfs)
    df_country_raw, df_wld_raw = process_metadata_and_split(merged_df, meta_df)

    df_country_calc = compute_derived_columns(df_country_raw)
    df_wld_calc = compute_derived_columns(df_wld_raw)

    validate_country_table(df_country_calc)

    df_country_out, df_wld_final = write_main_tables(df_country_calc, df_wld_calc)
    build_and_write_summary_tables(df_country_out, df_wld_final)
    build_and_write_missing_table(df_country_out)
    build_and_write_walkthrough_tables(df_country_out)

    run_verification_checks(df_country_out, df_wld_final)
    print("Data preparation complete!")


if __name__ == "__main__":
    main()
