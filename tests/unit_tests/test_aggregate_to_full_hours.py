"""Unit tests for aggregate_to_full_hours."""

import zoneinfo

import pandas as pd
import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.import_statistics.import_service_aggregate_helper import aggregate_to_full_hours

BERLIN = zoneinfo.ZoneInfo("Europe/Berlin")


def _starts(values: list[str], tz: zoneinfo.ZoneInfo = BERLIN) -> pd.Series:
    return pd.Series(pd.to_datetime(values)).dt.tz_localize(tz)


def test_quarter_hour_deltas_are_summed_per_hour() -> None:
    """Four 15-minute deltas become one hourly delta."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 8,
            "start": _starts([f"2026-01-10 {h:02d}:{m:02d}" for h in (10, 11) for m in (0, 15, 30, 45)]),
            "unit": ["kWh"] * 8,
            "delta": [0.1, 0.2, 0.3, 0.4, 1.0, 1.0, 1.0, 1.0],
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert warnings == []
    assert list(result.columns) == ["statistic_id", "start", "unit", "delta"]
    assert result["start"].tolist() == _starts(["2026-01-10 10:00", "2026-01-10 11:00"]).tolist()
    assert result["delta"].tolist() == pytest.approx([1.0, 4.0])
    assert (result["start"].dt.minute == 0).all()


def test_measurements_use_mean_min_max() -> None:
    """Half-hour measurements become hourly mean of means, min of mins, max of maxes."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor.temp", "sensor.temp"],
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:30"]),
            "unit": ["°C", "°C"],
            "min": [18.0, 19.0],
            "max": [20.0, 22.0],
            "mean": [19.0, 21.0],
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert warnings == []
    row = result.iloc[0]
    assert (row["min"], row["max"], row["mean"]) == (18.0, 22.0, 20.0)


def test_statistics_are_aggregated_separately() -> None:
    """Rows of different statistics in the same hour are not mixed."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:a", "sensor:b", "sensor:a", "sensor:b"],
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:00", "2026-01-10 10:30", "2026-01-10 10:30"]),
            "unit": ["kWh"] * 4,
            "delta": [1.0, 10.0, 2.0, 20.0],
        }
    )

    result, _ = aggregate_to_full_hours(df)

    assert dict(zip(result["statistic_id"], result["delta"], strict=True)) == {"sensor:a": 3.0, "sensor:b": 30.0}


def test_hourly_input_is_unchanged() -> None:
    """Data that is already hourly passes through with the same values."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 3,
            "start": _starts(["2026-01-10 10:00", "2026-01-10 11:00", "2026-01-10 12:00"]),
            "unit": ["kWh"] * 3,
            "delta": [1.0, 2.0, 3.0],
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert warnings == []
    assert result["delta"].tolist() == [1.0, 2.0, 3.0]
    assert result["start"].tolist() == df["start"].tolist()


def test_incomplete_hour_is_reported() -> None:
    """An hour with a missing quarter is still summed, but named in a warning."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 7,
            "start": _starts([f"2026-01-10 10:{m:02d}" for m in (0, 15, 30, 45)] + [f"2026-01-10 11:{m:02d}" for m in (0, 15, 45)]),
            "unit": ["kWh"] * 7,
            "delta": [1.0] * 7,
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert result["delta"].tolist() == [4.0, 3.0]
    assert warnings == ["Statistic 'sensor:energy': hour starting 2026-01-10T11:00:00+01:00 has 3 of 4 values."]


def test_dst_fall_back_keeps_both_repeated_hours() -> None:
    """On the fall-back night the repeated 02:00 hour stays two separate hours."""
    # Europe/Berlin 2026-10-25: 02:00-03:00 happens twice (first +02:00, then +01:00).
    utc_starts = pd.date_range("2026-10-25 00:00", periods=8, freq="30min", tz="UTC")
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 8,
            "start": utc_starts.tz_convert(BERLIN),
            "unit": ["kWh"] * 8,
            "delta": [1.0] * 8,
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert warnings == []
    assert len(result) == 4
    assert result["delta"].tolist() == [2.0, 2.0, 2.0, 2.0]
    assert [ts.isoformat() for ts in result["start"]] == [
        "2026-10-25T02:00:00+02:00",
        "2026-10-25T02:00:00+01:00",
        "2026-10-25T03:00:00+01:00",
        "2026-10-25T04:00:00+01:00",
    ]


def test_missing_delta_value_makes_hour_empty() -> None:
    """An hour whose values are all missing stays missing instead of becoming 0."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 2,
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:30"]),
            "unit": ["kWh"] * 2,
            "delta": [float("nan"), float("nan")],
        }
    )

    result, _ = aggregate_to_full_hours(df)

    assert result["delta"].isna().all()


def test_duplicate_timestamps_raise() -> None:
    """Duplicate rows would be counted twice, so they are rejected."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 2,
            "start": _starts(["2026-01-10 10:15", "2026-01-10 10:15"]),
            "unit": ["kWh"] * 2,
            "delta": [1.0, 1.0],
        }
    )

    with pytest.raises(HomeAssistantError, match=r"Duplicate timestamps.*\(rows \[2, 3\]\)"):
        aggregate_to_full_hours(df)


def test_non_numeric_values_raise() -> None:
    """Text in a value column is reported instead of being concatenated."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 2,
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:30"]),
            "unit": ["kWh"] * 2,
            "delta": ["1.0", "n/a"],
        }
    )

    with pytest.raises(HomeAssistantError, match=r"Non-numeric values.*\(rows \[3\]\)"):
        aggregate_to_full_hours(df)


def test_sum_state_only_file_is_unchanged() -> None:
    """Cumulative sum/state readings are not aggregated; validation reports sub-hourly rows as before."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 2,
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:30"]),
            "unit": ["kWh"] * 2,
            "sum": [1.0, 2.0],
            "state": [1.0, 2.0],
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert warnings == []
    pd.testing.assert_frame_equal(result, df)


def test_mixed_file_aggregates_only_non_cumulative_statistics() -> None:
    """In a mixed file, delta and mean statistics are aggregated, sum/state statistics are left alone."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:delta", "sensor:delta", "sensor.temp", "sensor.temp", "sensor:meter", "sensor:meter"],
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:30"] * 3),
            "unit": ["kWh", "kWh", "°C", "°C", "kWh", "kWh"],
            "delta": [1.0, 2.0, None, None, None, None],
            "mean": [None, None, 19.0, 21.0, None, None],
            "min": [None, None, 18.0, 20.0, None, None],
            "max": [None, None, 20.0, 22.0, None, None],
            "sum": [None, None, None, None, 5.0, 6.0],
            "state": [None, None, None, None, 5.0, 6.0],
        }
    )

    result, _ = aggregate_to_full_hours(df)

    assert list(result.columns) == list(df.columns)
    by_id = dict(tuple(result.groupby("statistic_id")))
    assert by_id["sensor:delta"]["delta"].tolist() == [3.0]
    assert by_id["sensor:delta"]["sum"].isna().all()
    assert by_id["sensor.temp"][["mean", "min", "max"]].to_numpy().tolist() == [[20.0, 18.0, 22.0]]
    assert by_id["sensor:meter"]["sum"].tolist() == [5.0, 6.0]
    assert by_id["sensor:meter"]["start"].tolist() == _starts(["2026-01-10 10:00", "2026-01-10 10:30"]).tolist()


def test_unparsed_timestamps_are_kept_and_attrs_preserved() -> None:
    """Rows with an invalid start stay in the result so their errors are still reported."""
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 3,
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:30", "2026-01-10 11:00"]),
            "unit": ["kWh"] * 3,
            "delta": [1.0, 1.0, 5.0],
        }
    )
    df.loc[2, "start"] = pd.NaT
    df.attrs["validation_errors"] = ["Invalid timestamp format at row 4"]

    result, _ = aggregate_to_full_hours(df)

    assert len(result) == 2
    assert result["start"].isna().sum() == 1
    assert result.attrs["validation_errors"] == ["Invalid timestamp format at row 4"]


def test_half_hour_offset_timezone_uses_local_full_hours() -> None:
    """In a timezone with a 30-minute offset, rows are combined into local full hours."""
    kolkata = zoneinfo.ZoneInfo("Asia/Kolkata")
    df = pd.DataFrame(
        {
            "statistic_id": ["sensor:energy"] * 4,
            "start": _starts(["2026-01-10 10:00", "2026-01-10 10:15", "2026-01-10 10:30", "2026-01-10 10:45"], kolkata),
            "unit": ["kWh"] * 4,
            "delta": [1.0, 1.0, 1.0, 1.0],
        }
    )

    result, warnings = aggregate_to_full_hours(df)

    assert warnings == []
    assert [ts.isoformat() for ts in result["start"]] == ["2026-01-10T10:00:00+05:30"]
    assert result["delta"].tolist() == [4.0]
