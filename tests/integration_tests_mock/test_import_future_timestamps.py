"""Mock integration tests for opting in to recent/future timestamps."""

import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import ServiceCall

from custom_components.import_statistics import async_setup
from custom_components.import_statistics.const import ATTR_ALLOW_FUTURE_TIMESTAMPS, ATTR_FILENAME
from tests.conftest import call_service_expect_error, get_service_handler, mock_async_add_executor_job


@pytest.mark.asyncio
@pytest.mark.parametrize("import_type", ["file", "json"])
async def test_future_timestamps_require_opt_in_and_work_for_both_import_types(import_type: str) -> None:
    """Reject future timestamps by default, while the same opt-in works for file and JSON imports."""
    with tempfile.TemporaryDirectory() as tmpdir:
        hass = MagicMock()
        hass.config = MagicMock()
        hass.config.config_dir = tmpdir
        hass.config.time_zone = "UTC"
        hass.async_add_executor_job = mock_async_add_executor_job
        hass.states = MagicMock()
        await async_setup(hass, {})

        if import_type == "file":
            (Path(tmpdir) / "future.tsv").write_text(
                "statistic_id\tstart\tunit\tsum\tstate\ncustom:energy\t01.01.2099 00:00\tkWh\t1\t1\ncustom:energy\t01.01.2100 00:00\tkWh\t2\t2\n",
                encoding="utf-8",
            )
            service_name = "import_from_file"
            data = {ATTR_FILENAME: "future.tsv", "delimiter": "\t", "timezone_identifier": "UTC"}
        else:
            service_name = "import_from_json"
            data = {
                "timezone_identifier": "UTC",
                "entities": [
                    {
                        "id": "custom:energy",
                        "unit": "kWh",
                        "values": [
                            {"datetime": "01.01.2099 00:00", "sum": 1, "state": 1},
                            {"datetime": "01.01.2100 00:00", "sum": 2, "state": 2},
                        ],
                    }
                ],
            }

        handler = get_service_handler(hass, service_name)

        with (
            patch("custom_components.import_statistics.import_service._validate_dataframe_entities", new=AsyncMock(return_value=[])),
            patch("custom_components.import_statistics.import_service._build_import_statistics", new=AsyncMock(return_value=({}, []))),
            patch("custom_components.import_statistics.import_service.import_stats", new=AsyncMock(return_value={})),
        ):
            error = await call_service_expect_error(handler, ServiceCall(hass, "import_statistics", service_name, data))
            assert "too recent" in str(error)
            error_log = (Path(tmpdir) / "import_errors.log").read_text(encoding="utf-8")
            assert "at row 2" in error_log
            assert "at row 3" in error_log

            data[ATTR_ALLOW_FUTURE_TIMESTAMPS] = True
            result = await handler(ServiceCall(hass, "import_statistics", service_name, data))

        assert result == {}
