"""The aggregate_to_hours example files in assets/ import as documented in the README."""

from pathlib import Path

import pytest
from homeassistant.core import ServiceCall

from custom_components.import_statistics.const import ATTR_DECIMAL, ATTR_DELIMITER, ATTR_TIMEZONE_IDENTIFIER
from custom_components.import_statistics.import_service_aggregate_helper import aggregate_to_full_hours
from custom_components.import_statistics.import_service_helper import prepare_data_to_import

ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "assets"


def _load_and_aggregate(filename: str) -> tuple:
    data = {ATTR_DECIMAL: "dot ('.')", ATTR_TIMEZONE_IDENTIFIER: "Europe/Vienna", ATTR_DELIMITER: "\t"}
    call = ServiceCall("import_statistics", "import_from_file", data, data)
    df, *_ = prepare_data_to_import(str(ASSETS_DIR / filename), call, "UTC")
    return aggregate_to_full_hours(df)


def test_delta_15min_example_sums_quarter_hours() -> None:
    """Twelve 15-minute deltas become three hourly deltas."""
    result, warnings = _load_and_aggregate("delta_15min.tsv")

    assert warnings == []
    assert [ts.strftime("%d.%m.%Y %H:%M") for ts in result["start"]] == ["01.01.2026 00:00", "01.01.2026 01:00", "01.01.2026 02:00"]
    assert result["delta"].tolist() == pytest.approx([0.42, 0.32, 1.06])


def test_min_max_mean_30min_example_combines_half_hours() -> None:
    """Six 30-minute measurements become three hourly rows."""
    result, warnings = _load_and_aggregate("min_max_mean_30min.tsv")

    assert warnings == []
    assert result["min"].tolist() == pytest.approx([19.8, 19.5, 19.3])
    assert result["max"].tolist() == pytest.approx([20.6, 20.0, 19.8])
    assert result["mean"].tolist() == pytest.approx([20.2, 19.75, 19.55])
