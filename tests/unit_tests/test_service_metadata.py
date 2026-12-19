"""Tests for import statistics service metadata."""

from pathlib import Path

import yaml


SERVICE_METADATA = Path(__file__).parents[2] / "custom_components" / "import_statistics" / "services.yaml"


def test_json_import_options_are_optional_but_file_import_options_remain_required() -> None:
    """Only JSON import controls are optional in Home Assistant's service UI."""
    metadata = yaml.safe_load(SERVICE_METADATA.read_text(encoding="utf-8"))

    for field_name in ("ignore_unknown_entities", "allow_future_timestamps", "aggregate_to_hours"):
        assert metadata["import_from_file"]["fields"][field_name]["required"] is True
        json_field = metadata["import_from_json"]["fields"][field_name]
        assert json_field["required"] is False
        assert json_field["default"] is False
