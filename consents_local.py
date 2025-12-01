# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "altair==6.0.0",
#     "duckdb==1.4.2",
#     "marimo",
#     "pandas==2.3.3",
#     "polars==1.35.2",
#     "requests==2.32.5",
#     "vegafusion==2.0.3",
#     "vl-convert-python==1.8.0",
# ]
# ///

import marimo

__generated_with = "0.18.1"
app = marimo.App(width="full")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Setup
    """)
    return


@app.cell
def _():
    import marimo as mo
    import requests
    from pathlib import Path
    from io import BytesIO
    import zipfile
    import duckdb
    import altair as alt
    import pandas as pd
    return BytesIO, Path, alt, duckdb, mo, requests, zipfile


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Helper functions
    """)
    return


@app.cell
def _(BytesIO, Path, requests, zipfile):
    def extract_remote_zip(url, extract_to, chunk_size=8192):
        """Download and extract with progress visibility."""
        extract_path = Path(extract_to)
        extract_path.mkdir(parents=True, exist_ok=True)

        # Stream download for large files
        response = requests.get(url, stream=True)
        response.raise_for_status()

        # Save to temp file if it's large, or use BytesIO for small files
        with zipfile.ZipFile(BytesIO(response.content)) as zip_file:
            print(f"Extracting {len(zip_file.namelist())} files...")
            zip_file.extractall(extract_to)
            print(f"Extracted to {extract_to}")
        return (extract_remote_zip,)
    return (extract_remote_zip,)


@app.cell
def _(Path, duckdb):
    def load_csvs_to_duckdb(csv_folder, db_path="dbs/consents.duckdb"):
        csv_path = Path(csv_folder)
        db_file = Path(db_path)
        db_file.parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(db_path)

        con.execute("CREATE SCHEMA IF NOT EXISTS raw")

        for csv_file in csv_path.glob("*.csv"):
            # Clean up table name - replace spaces/hyphens, strip trailing underscores
            table_name = (
                csv_file.stem.replace(" ", "_")
                .replace("-", "_")
                .lower()
                .rstrip("_")
            )

            print(f"Loading {csv_file.name} -> raw.{table_name}")

            # Use quoted identifier and set all_varchar to avoid type inference issues
            con.execute(f"""
                CREATE OR REPLACE TABLE raw."{table_name}" AS
                SELECT * FROM read_csv_auto(
                    '{csv_file}',
                    header=true,
                    normalize_names=true,
                    all_varchar=true
                )
            """)

            # Quote the table name in the count query too
            count = con.execute(
                f'SELECT COUNT(*) FROM raw."{table_name}"'
            ).fetchone()[0]
            print(f"  ✓ {count:,} rows")

        con.close()
    return (load_csvs_to_duckdb,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Download and load data
    """)
    return


@app.cell(hide_code=True)
def _(extract_remote_zip):
    extract_remote_zip("https://www.stats.govt.nz/assets/Uploads/Building-consents-issued/Building-consents-issued-September-2025/Download-data/new-dwellings-consented-by-statistical-area-2-september-2025.zip","./data/consents/")
    return


@app.cell
def _(load_csvs_to_duckdb):
    load_csvs_to_duckdb('./data/consents/', 'dbs/consents.duckdb' )
    return


@app.cell
def _(duckdb):
    consents = duckdb.connect("./dbs/consents.duckdb")
    return (consents,)


@app.cell
def _(consents, mo):
    _df = mo.sql(
        f"""
        SELECT * FROM "raw"."new_dwellings_consented_by_2025_statistical_area_2_(monthly)" LIMIT 100
        """,
        engine=consents
    )
    return


@app.cell
def _(consents, mo):
    _df = mo.sql(
        f"""
        CREATE SCHEMA IF NOT EXISTS tidy;

        CREATE OR REPLACE TABLE tidy.statistical_area_consents AS
        SELECT
            CAST(_month AS DATE) AS month,
            sa2_code,
            sa2_name,
            territorial_authority,
            CAST(total_dwelling_units AS INTEGER) AS total_dwelling_units,
            CAST(houses AS INTEGER) AS houses,
            CAST(apartments AS INTEGER) AS apartments,
            CAST(retirement_village_units AS INTEGER) AS retirement_village_units,
            CAST(townhouses_flats_units_other AS INTEGER) AS townhouses_flats_units_other
        FROM "raw"."new_dwellings_consented_by_2025_statistical_area_2_(monthly)"
        """,
        engine=consents
    )
    return


@app.cell
def _(consents, mo):
    suburbs_df = mo.sql(
        f"""
        SELECT DISTINCT sa2_name FROM tidy.statistical_area_consents ORDER BY sa2_name
        """,
        engine=consents
    )
    return (suburbs_df,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Let's make some charts
    """)
    return


@app.cell
def _(consents, mo):
    date_range_df = mo.sql(
        f"""
        SELECT MIN(month) AS min_date, MAX(month) AS max_date FROM tidy.statistical_area_consents
        """,
        engine=consents
    )
    return (date_range_df,)


@app.cell(hide_code=True)
def _(date_range_df, mo, suburbs_df):
    suburb_select = mo.ui.multiselect(
        options=suburbs_df["sa2_name"].to_list(),
        value=["Milldale"],
        label="Suburbs (up to 3)",
        max_selections=3,
    )
    date_slider = mo.ui.date_range(
        start=date_range_df["min_date"][0],
        stop=date_range_df["max_date"][0],
        value=(date_range_df["min_date"][0], date_range_df["max_date"][0]),
        label="Date Range",
    )
    split_toggle = mo.ui.checkbox(label="Split by dwelling type")
    mo.hstack([suburb_select, date_slider, split_toggle])
    return date_slider, split_toggle, suburb_select


@app.cell
def _(mo, suburb_select):
    mo.md(f"**Selected:** {', '.join(suburb_select.value)}") if suburb_select.value else mo.md("_No suburbs selected_")
    return


@app.cell(hide_code=True)
def _(consents, date_slider, mo, suburb_select):
    _suburbs_list = ", ".join([f"'{s}'" for s in suburb_select.value]) if suburb_select.value else "''"
    filtered_consents = mo.sql(
        f"""
        SELECT * FROM tidy.statistical_area_consents
        WHERE sa2_name IN ({_suburbs_list})
        AND month >= '{date_slider.value[0]}'
        AND month <= '{date_slider.value[1]}'
        ORDER BY sa2_name, month
        """,
        output=False,
        engine=consents
    )
    return (filtered_consents,)


@app.cell(hide_code=True)
def _(alt, filtered_consents, suburb_select):
    _base = alt.Chart(filtered_consents)

    _bars = _base.transform_calculate(
        series="'Monthly'"
    ).mark_bar(opacity=0.9).encode(
        x=alt.X(
            "yearmonth(month):T",
            title="",
            axis=alt.Axis(format="%Y", tickCount="year", labelAngle=0, grid=False),
        ),
        y=alt.Y(
            "total_dwelling_units:Q",
            title="Dwellings",
            axis=alt.Axis(grid=False),
        ),
        color=alt.Color(
            "series:N",
            scale=alt.Scale(domain=["Monthly"], range=["#bdbdbd"]),
            legend=alt.Legend(title=None, orient="top"),
        ),
        tooltip=[
            alt.Tooltip("sa2_name:N", title="Suburb"),
            alt.Tooltip("month:T", format="%b %Y", title="Month"),
            alt.Tooltip("total_dwelling_units:Q", format=",.0f", title="Total"),
            alt.Tooltip("houses:Q", format=",.0f", title="Houses"),
            alt.Tooltip("apartments:Q", format=",.0f", title="Apartments"),
            alt.Tooltip("townhouses_flats_units_other:Q", format=",.0f", title="Townhouses/Flats"),
        ],
    )

    _rolling = _base.transform_window(
        rolling_avg="mean(total_dwelling_units)",
        frame=[-11, 0],
        sort=[{"field": "month"}],
        groupby=["sa2_name"],
    ).transform_calculate(
        series="'12-Month Average'"
    ).mark_line(strokeWidth=2.5).encode(
        x="yearmonth(month):T",
        y=alt.Y("rolling_avg:Q"),
        color=alt.Color(
            "series:N",
            scale=alt.Scale(domain=["12-Month Average"], range=["#e6550d"]),
            legend=alt.Legend(title=None, orient="top"),
        ),
        tooltip=[
            alt.Tooltip("sa2_name:N", title="Suburb"),
            alt.Tooltip("month:T", format="%b %Y", title="Month"),
            alt.Tooltip("rolling_avg:Q", format=",.1f", title="12-Month Avg"),
        ],
    )

    _combined = (_bars + _rolling).properties(height=250, width=800).resolve_scale(color="independent")

    if len(suburb_select.value) > 1:
        _chart = _combined.facet(
            row=alt.Row("sa2_name:N", title=None, header=alt.Header(labelAngle=0, labelAlign="left"))
        ).properties(title="Dwelling Consents Comparison")
    else:
        _chart = _combined.properties(title=suburb_select.value[0] if suburb_select.value else "Select a suburb")
    _chart
    return


@app.cell(hide_code=True)
def _(alt, filtered_consents, split_toggle, suburb_select):
    _color_scale = alt.Scale(
        domain=["Houses", "Apartments", "Retirement", "Townhouses/Flats"],
        range=["#4c78a8", "#f58518", "#e45756", "#72b7b2"],
    )

    _base = (
        alt.Chart(filtered_consents)
        .transform_fold(
            ["houses", "apartments", "retirement_village_units", "townhouses_flats_units_other"],
            as_=["type", "units"],
        )
        .transform_calculate(
            type_label="datum.type === 'houses' ? 'Houses' : datum.type === 'apartments' ? 'Apartments' : datum.type === 'retirement_village_units' ? 'Retirement' : 'Townhouses/Flats'"
        )
    )

    if split_toggle.value:
        _inner = (
            _base.mark_area(interpolate="monotone", opacity=0.8)
            .encode(
                x=alt.X(
                    "yearmonth(month):T",
                    title="",
                    axis=alt.Axis(format="%Y", tickCount="year", labelAngle=0, grid=False),
                ),
                y=alt.Y("units:Q", title="", axis=alt.Axis(grid=False)),
                color=alt.Color("type_label:N", scale=_color_scale, legend=None),
                tooltip=[
                    alt.Tooltip("sa2_name:N", title="Suburb"),
                    alt.Tooltip("month:T", format="%b %Y", title="Month"),
                    alt.Tooltip("type_label:N", title="Type"),
                    alt.Tooltip("units:Q", format=",.0f", title="Units"),
                ],
            )
            .properties(height=80, width=400)
        )
        _chart = _inner.facet(
            row=alt.Row("type_label:N", title=None, header=alt.Header(labelAngle=0, labelAlign="left")),
            column=alt.Column("sa2_name:N", title=None, header=alt.Header(labelAngle=0)),
        ).properties(title="Dwelling Type Breakdown")
    else:
        _inner = (
            _base.mark_area(interpolate="monotone")
            .encode(
                x=alt.X(
                    "yearmonth(month):T",
                    title="",
                    axis=alt.Axis(format="%Y", tickCount="year", labelAngle=0, grid=False),
                ),
                y=alt.Y(
                    "units:Q",
                    title="",
                    stack="center",
                    axis=alt.Axis(grid=False, labels=False, ticks=False),
                ),
                color=alt.Color(
                    "type_label:N",
                    scale=_color_scale,
                    legend=alt.Legend(title=None, orient="top"),
                ),
                tooltip=[
                    alt.Tooltip("sa2_name:N", title="Suburb"),
                    alt.Tooltip("month:T", format="%b %Y", title="Month"),
                    alt.Tooltip("type_label:N", title="Type"),
                    alt.Tooltip("units:Q", format=",.0f", title="Units"),
                ],
            )
            .properties(height=300, width=400)
        )
        if len(suburb_select.value) > 1:
            _chart = _inner.facet(
                column=alt.Column("sa2_name:N", title=None, header=alt.Header(labelAngle=0))
            ).properties(title="Dwelling Type Breakdown")
        else:
            _chart = _inner.properties(
                title=f"Dwelling Type Breakdown: {suburb_select.value[0] if suburb_select.value else ''}",
                width=800,
                height=600,
            )
    _chart
    return


@app.cell
def _(filtered_consents):
    filtered_consents
    return


if __name__ == "__main__":
    app.run()
