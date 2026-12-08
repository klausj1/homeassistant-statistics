"""Integration tests for the aggregate_to_hours import option."""

import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import ServiceCall

from custom_components.import_statistics import async_setup
from custom_components.import_statistics.const import (
    ATTR_AGGREGATE_TO_HOURS,
    ATTR_DECIMAL,
    ATTR_DELIMITER,
    ATTR_FILENAME,
    ATTR_TIMEZONE_IDENTIFIER,
)
from custom_components.import_statistics.helpers import DeltaReferenceType
from tests.conftest import (
    call_service_expect_error,
    create_mock_recorder_instance,
    create_mock_states_with_unit,
    get_service_handler,
    mock_async_add_executor_job,
)

QUARTER_HOUR_DELTAS = (
    "statistic_id\tstart\tunit\tdelta\n"
    "counter.energy\t01.01.2022 00:00\tkWh\t0.25\n"
    "counter.energy\t01.01.2022 00:15\tkWh\t0.25\n"
    "counter.energy\t01.01.2022 00:30\tkWh\t0.25\n"
    "counter.energy\t01.01.2022 00:45\tkWh\t0.25\n"
    "counter.energy\t01.01.2022 01:00\tkWh\t1.0\n"
    "counter.energy\t01.01.2022 01:15\tkWh\t1.0\n"
    "counter.energy\t01.01.2022 01:45\tkWh\t1.0\n"
)


def _setup_hass(tmpdir: str, unit: str) -> MagicMock:
    hass = MagicMock()
    hass.config = MagicMock()
    hass.config.config_dir = tmpdir
    hass.config.time_zone = "UTC"
    hass.async_add_executor_job = mock_async_add_executor_job
    hass.states = create_mock_states_with_unit(unit)
    return hass


def _file_call(hass: MagicMock, filename: str, **options: object) -> ServiceCall:
    return ServiceCall(
        hass,
        "import_statistics",
        "import_from_file",
        {
            ATTR_FILENAME: filename,
            ATTR_TIMEZONE_IDENTIFIER: "UTC",
            ATTR_DELIMITER: "\t",
            ATTR_DECIMAL: "dot ('.')",
            **options,
        },
    )


class TestAggregateToHoursImport:
    """Import sub-hourly files with and without the aggregate_to_hours option."""

    @pytest.mark.asyncio
    async def test_quarter_hour_deltas_import_as_hourly_values(self) -> None:
        """15-minute deltas are summed per hour, and the incomplete hour is reported in the response."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "kWh")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "quarter.tsv").write_text(QUARTER_HOUR_DELTAS)

            mock_reference = {
                "counter.energy": {
                    "reference": {"start": None, "sum": 100.0, "state": 200.0},
                    "ref_type": DeltaReferenceType.OLDER_REFERENCE,
                }
            }
            with (
                patch("custom_components.import_statistics.import_service.prepare_delta_handling", new_callable=AsyncMock) as mock_prepare_delta,
                patch("custom_components.import_statistics.import_service.async_import_statistics") as mock_import,
                patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()),
            ):
                mock_prepare_delta.return_value = mock_reference
                response = await import_handler(_file_call(hass, "quarter.tsv", **{ATTR_AGGREGATE_TO_HOURS: True}))

            statistics = mock_import.call_args[0][2]
            assert [stat["start"].hour for stat in statistics] == [0, 1]
            assert [stat["sum"] for stat in statistics] == pytest.approx([101.0, 104.0])
            assert [stat["state"] for stat in statistics] == pytest.approx([201.0, 204.0])
            assert response["imported_rows"] == 2
            assert response["aggregation_warnings"] == ["Statistic 'counter.energy': hour starting 2022-01-01T01:00:00+00:00 has 3 of 4 values."]

    @pytest.mark.asyncio
    async def test_quarter_hour_rows_are_rejected_without_option(self) -> None:
        """Without the option, the existing full-hour validation still applies."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "kWh")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "quarter.tsv").write_text(QUARTER_HOUR_DELTAS)

            with (
                patch("custom_components.import_statistics.import_service.prepare_delta_handling", new_callable=AsyncMock),
                patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()),
            ):
                error = await call_service_expect_error(import_handler, _file_call(hass, "quarter.tsv"))

            assert "The timestamp must be a full hour" in str(error)

    @pytest.mark.asyncio
    async def test_half_hour_measurements_import_as_hourly_mean_min_max(self) -> None:
        """30-minute mean/min/max rows become one hourly row; no warnings key when nothing is missing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "°C")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "temp.tsv").write_text(
                "statistic_id\tstart\tunit\tmean\tmin\tmax\n"
                "sensor.temperature\t01.01.2022 00:00\t°C\t19.0\t18.0\t20.0\n"
                "sensor.temperature\t01.01.2022 00:30\t°C\t21.0\t19.0\t22.0\n"
            )

            with (
                patch("custom_components.import_statistics.import_service.async_import_statistics") as mock_import,
                patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()),
            ):
                response = await import_handler(_file_call(hass, "temp.tsv", **{ATTR_AGGREGATE_TO_HOURS: "true"}))

            statistics = mock_import.call_args[0][2]
            assert len(statistics) == 1
            assert (statistics[0]["mean"], statistics[0]["min"], statistics[0]["max"]) == pytest.approx((20.0, 18.0, 22.0))
            assert response["aggregation_warnings"] == []

    @pytest.mark.asyncio
    async def test_invalid_subhour_measurement_reports_original_row(self) -> None:
        """Validate sub-hourly values before aggregation changes their source row numbers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "°C")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "temp.tsv").write_text(
                "statistic_id\tstart\tunit\tmean\tmin\tmax\n"
                "sensor.temperature\t01.01.2022 00:00\t°C\t19.0\t18.0\t20.0\n"
                "sensor.temperature\t01.01.2022 00:30\t°C\t25.0\t30.0\t40.0\n"
            )

            with patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()):
                error = await call_service_expect_error(
                    import_handler,
                    _file_call(hass, "temp.tsv", **{ATTR_AGGREGATE_TO_HOURS: True}),
                )

            assert "Invalid values at row 3" in str(error)

    @pytest.mark.asyncio
    async def test_aggregate_import_logs_all_original_row_validation_errors(self) -> None:
        """A single aggregate import reports every source-row validation error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "°C")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "temp.tsv").write_text(
                "statistic_id\tstart\tunit\tmin\tmax\tmean\n"
                "sensor:living_room_temperature\t01.01.2026 00:00\t°C\t20.1\t20.6\t21.0\n"
                "sensor:living_room_temperature\t01.01.2026 00:30\t°C\t19.8\t20.3\t20.0\n"
                "sensor:living_room_temperature\t01.01.2026 01:00\t°C\t18.6\t20.0\t19.0\n"
                "sensor:living_room_temperature\t01.01.2026 01:30\t°C\t19.5\t19.9\t20.0\n"
                "sensor:living_room_temperature\t01.01.2026 02:00\t°C\t19.0\t22.0\t20.0\n"
                "sensor:living_room_temperature\t01.01.2026 02:30\t°C\t19.3\t33.0\t30.0\n"
            )

            with patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()):
                error = await call_service_expect_error(
                    import_handler,
                    _file_call(hass, "temp.tsv", **{ATTR_AGGREGATE_TO_HOURS: True}),
                )

            assert "Invalid values at row 2" in str(error)
            assert "import_errors.log" in str(error)
            error_lines = (Path(tmpdir) / "import_errors.log").read_text().splitlines()
            assert len(error_lines) == 2
            assert error_lines[0].startswith("2: Invalid values at row 2")
            assert error_lines[1].startswith("5: Invalid values at row 5")

    @pytest.mark.asyncio
    async def test_subhour_cumulative_counter_is_still_rejected(self) -> None:
        """Cumulative rows are not aggregated and must still satisfy the full-hour rule."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "kWh")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "counter.tsv").write_text(
                "statistic_id\tstart\tunit\tsum\tstate\ncounter.energy\t01.01.2022 00:00\tkWh\t10.0\t10.0\ncounter.energy\t01.01.2022 00:30\tkWh\t11.0\t11.0\n"
            )

            with patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()):
                error = await call_service_expect_error(
                    import_handler,
                    _file_call(hass, "counter.tsv", **{ATTR_AGGREGATE_TO_HOURS: True}),
                )

            assert "Invalid timestamp at row 3" in str(error)

    @pytest.mark.asyncio
    async def test_json_import_supports_option(self) -> None:
        """The option works the same way for import_from_json."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "°C")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_json")
            call = ServiceCall(
                hass,
                "import_statistics",
                "import_from_json",
                {
                    ATTR_TIMEZONE_IDENTIFIER: "UTC",
                    ATTR_AGGREGATE_TO_HOURS: True,
                    "entities": [
                        {
                            "id": "sensor.temperature",
                            "unit": "°C",
                            "values": [
                                {"datetime": "01.01.2022 00:00", "mean": 19.0, "min": 18.0, "max": 20.0},
                                {"datetime": "01.01.2022 00:30", "mean": 21.0, "min": 19.0, "max": 22.0},
                            ],
                        }
                    ],
                },
            )

            with (
                patch("custom_components.import_statistics.import_service.async_import_statistics") as mock_import,
                patch("custom_components.import_statistics.import_service.get_instance", return_value=create_mock_recorder_instance()),
            ):
                await import_handler(call)

            statistics = mock_import.call_args[0][2]
            assert len(statistics) == 1
            assert statistics[0]["mean"] == pytest.approx(20.0)

    @pytest.mark.asyncio
    async def test_invalid_option_value_is_rejected(self) -> None:
        """A non-boolean option value gives a clear error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            hass = _setup_hass(tmpdir, "kWh")
            await async_setup(hass, {})
            import_handler = get_service_handler(hass, "import_from_file")
            (Path(tmpdir) / "quarter.tsv").write_text(QUARTER_HOUR_DELTAS)

            error = await call_service_expect_error(import_handler, _file_call(hass, "quarter.tsv", **{ATTR_AGGREGATE_TO_HOURS: "maybe"}))

            assert "aggregate_to_hours must be a boolean" in str(error)
