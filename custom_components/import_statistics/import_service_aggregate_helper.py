"""Aggregate sub-hourly rows (e.g. 15- or 30-minute values) into full-hour rows."""

from __future__ import annotations

import pandas as pd

from custom_components.import_statistics import helpers

# How each value column is combined within one hour.
_AGGREGATIONS = {"delta": "sum", "mean": "mean", "min": "min", "max": "max"}
_ONE_HOUR = pd.Timedelta(hours=1)


def aggregate_to_full_hours(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """
    Combine rows that fall inside the same hour into one row per statistic and hour.

    ``delta`` values are summed; ``mean``/``min``/``max`` become the hourly average,
    minimum and maximum. Statistics with ``sum``/``state`` values are cumulative
    readings that cannot be combined this way; their rows are left unchanged, so the
    normal validation still reports any timestamp that is not a full hour.

    Each row goes to the full local hour it falls in (in the timezone of ``start``). The two
    repeated hours of a DST fall-back night stay separate.

    Args:
    ----
        df: DataFrame after timestamp parsing (``start`` is timezone-aware).
            Rows with an unparsable ``start`` (NaT) are kept unchanged; their
            errors are already recorded by the parser.

    Returns:
    -------
        Tuple of (aggregated DataFrame, warnings). Warnings name hours that contain
        fewer values than the statistic's usual interval implies (incomplete hours).

    Raises:
    ------
        HomeAssistantError: On duplicate timestamps for one statistic or non-numeric values.

    """
    value_columns = [column for column in _AGGREGATIONS if column in df.columns]
    if not value_columns:
        return df, []

    keep = df["start"].isna()
    counter_columns = [column for column in ("sum", "state") if column in df.columns]
    if counter_columns:
        cumulative_ids = df.loc[df[counter_columns].notna().any(axis=1), "statistic_id"].unique()
        keep |= df["statistic_id"].isin(cumulative_ids)

    to_aggregate = df[~keep]
    if to_aggregate.empty:
        return df, []

    duplicated = to_aggregate.duplicated(subset=["statistic_id", "start"], keep=False)
    if duplicated.any():
        rows = [int(index) + 2 for index in to_aggregate.index[duplicated]]
        helpers.handle_error(f"Duplicate timestamps cannot be aggregated to full hours (rows {rows}). Remove the duplicates first.")

    numeric = to_aggregate[value_columns].apply(pd.to_numeric, errors="coerce")
    not_numeric = numeric.isna() & to_aggregate[value_columns].notna()
    if not_numeric.any(axis=None):
        rows = [int(index) + 2 for index in to_aggregate.index[not_numeric.any(axis=1)]]
        helpers.handle_error(f"Non-numeric values cannot be aggregated to full hours (rows {rows}).")
    to_aggregate = to_aggregate.assign(**{column: numeric[column] for column in value_columns})

    start: pd.Series = to_aggregate["start"]  # type: ignore[assignment]
    timezone = start.dt.tz
    # Remove the minutes and seconds of the local time. Subtracting a duration works on the
    # absolute time, so the two repeated hours of a DST fall-back night stay separate, and
    # time zones with a 30- or 45-minute offset still get full local hours.
    offset_into_hour = pd.to_timedelta(start.dt.minute * 60 + start.dt.second, unit="s") + pd.to_timedelta(start.dt.microsecond, unit="us")
    work = to_aggregate.assign(_hour=(start - offset_into_hour).dt.tz_convert("UTC"))
    grouped = work.groupby(["statistic_id", "_hour"], sort=False)

    aggregations: dict[str, str] = {column: _AGGREGATIONS[column] for column in value_columns}
    aggregations["unit"] = "first"
    result = grouped.agg(aggregations)
    if "delta" in value_columns:
        # min_count=1: an hour without any delta value stays empty instead of becoming 0.
        result["delta"] = grouped["delta"].sum(min_count=1)

    warnings = _incomplete_hour_warnings(work, grouped.size())

    result = result.reset_index().rename(columns={"_hour": "start"})
    result["start"] = result["start"].dt.tz_convert(timezone)
    result = result.reindex(columns=df.columns)

    combined = pd.concat([result, df[keep]], ignore_index=True)
    combined.attrs = dict(df.attrs)
    return combined, warnings


def _incomplete_hour_warnings(work: pd.DataFrame, counts: pd.Series) -> list[str]:
    """Return a warning for each hour with fewer values than the statistic's usual interval implies."""
    warnings = []
    for statistic_id, group in work.groupby("statistic_id", sort=False):
        steps = group["start"].sort_values().diff().dropna()
        steps = steps[steps > pd.Timedelta(0)]
        if steps.empty:
            continue
        step = steps.min()
        if step >= _ONE_HOUR or _ONE_HOUR % step != pd.Timedelta(0):
            continue
        expected = int(_ONE_HOUR / step)
        statistic_counts = counts.xs(statistic_id, level="statistic_id")
        short = statistic_counts[statistic_counts < expected]
        for hour, count in short.items():
            local_hour = hour.tz_convert(group["start"].dt.tz)
            warnings.append(f"Statistic '{statistic_id}': hour starting {local_hour.isoformat()} has {count} of {expected} values.")
    return warnings
