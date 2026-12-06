"""Helpers for the import_statistics integration."""

import datetime as dt
import json
import logging
import zoneinfo
from enum import Enum
from pathlib import Path
from typing import Any, NoReturn

import pandas as pd
import voluptuous as vol
from homeassistant.components.recorder.statistics import STATISTIC_UNIT_TO_UNIT_CONVERTER, UNIT_CLASS_TO_UNIT_CONVERTER, valid_statistic_id
from homeassistant.core import valid_entity_id
from homeassistant.exceptions import HomeAssistantError
from voluptuous.error import MultipleInvalid

_LOGGER = logging.getLogger(__name__)


class DeltaReferenceType(Enum):
    """Type of reference used for delta conversion."""

    OLDER_REFERENCE = "older"  # Reference is 1+ hour before oldest import
    NEWER_REFERENCE = "newer"  # Reference is at or after newest import


class AggregatedValidationError(HomeAssistantError):
    """A collection of validation errors that can be returned by a service."""

    def __init__(self, errors: list[str]) -> None:
        """Initialize the collected validation errors."""
        self.errors = errors
        super().__init__("\n".join(errors))


def handle_errors(errors: list[str]) -> None:
    """Log and raise all collected validation errors."""
    if not errors:
        return
    errors = list(dict.fromkeys(errors))
    handle_error(errors)


def get_source(statistic_id: str) -> str:
    """
    Get the source of a statistic based on the given statistic_id.

    Args:
    ----
        statistic_id (str): The ID of the statistic.

    Returns:
    -------
        str: The source of the statistic.

    Raises:
    ------
        ValueError: If the statistic_id is invalid.

    """
    if valid_entity_id(statistic_id):
        source = statistic_id.split(".", maxsplit=1)[0]
        if source == "recorder":
            handle_error(f"Invalid statistic_id {statistic_id}. DOMAIN 'recorder' is not allowed.")
        source = "recorder"
    elif valid_statistic_id(statistic_id):
        source = statistic_id.split(":", maxsplit=1)[0]
        if len(source) == 0:
            handle_error(f"Implementation error, this must not happen. Invalid statistic_id. (must not start with ':'): {statistic_id}")
        if source == "recorder":
            handle_error(f"Invalid statistic_id {statistic_id}. DOMAIN 'recorder' is not allowed.")
    else:
        handle_error(f"Statistic_id {statistic_id} is invalid. Use either an existing entity ID (containing a '.'), or a statistic id (containing a ':')")

    return source


def get_latest_allowed_statistic_timestamp() -> dt.datetime:
    """Return the newest recorder-safe timestamp, rounded down to a full hour."""
    now = dt.datetime.now(dt.UTC)
    return (now - dt.timedelta(minutes=65)).replace(minute=0, second=0, microsecond=0)


def is_not_in_future(newest_timestamp: dt.datetime) -> bool:
    """
    Check if the newest timestamp is not too recent (in the future from HA perspective).

    Home Assistant requires statistics to be at least 1 hour old.
    The newest allowed time is: current time - 65 minutes, truncated to the full hour.

    Args:
    ----
        newest_timestamp (dt.datetime): The newest timestamp in the import data (with timezone).

    Returns:
    -------
        bool: True if the timestamp is valid (not too recent).

    Raises:
    ------
        HomeAssistantError: If the timestamp is too recent (in the future).

    """
    max_allowed = get_latest_allowed_statistic_timestamp()
    newest_utc = newest_timestamp.astimezone(dt.UTC)

    if newest_utc > max_allowed:
        max_allowed_local = max_allowed.astimezone(newest_timestamp.tzinfo)
        msg = (
            f"Timestamp {newest_timestamp} is too recent. "
            f"The newest allowed timestamp is {max_allowed_local} (current time minus 65 minutes, truncated to full hour)."
        )
        handle_error(msg)

    return True


def are_columns_valid(df: pd.DataFrame) -> bool:
    """
    Check if the given DataFrame columns meet the required criteria.

    Args:
    ----
        df: dataFrame.

    Returns:
    -------
        bool: True if the columns meet the required criteria, False otherwise.

    """
    columns = df.columns

    errors = []

    # Check required columns: statistic_id, start, and unit (always required)
    if not ("statistic_id" in columns and "start" in columns and "unit" in columns):
        found_columns_num = len(columns)
        # embrace each column name with quotes for clarity
        found_columns_quoted = [f"'{col}'" for col in columns]
        found_columns_str = ", ".join(sorted(found_columns_quoted))
        error_str = "The file must contain the columns 'statistic_id', 'start' and 'unit'"
        error_str += f" (check delimiter). Number of found columns: {found_columns_num}. Found columns: {found_columns_str}"
        errors.append(error_str)

    # Delta may coexist with sparse measurement/counter columns when values are populated
    # only on specific rows. Ambiguity is resolved later using row-level populated data
    # and the selected counter_mode.

    # Define allowed columns based on the full export/import schema. Sparse mixed files
    # intentionally include both measurement and counter columns, and they are validated
    # at the row-data level instead of by column names alone.
    allowed_columns = {"statistic_id", "start", "unit", "mean", "min", "max", "sum", "state", "delta"}

    # Check for unknown columns
    unknown_columns = set(columns) - allowed_columns
    if unknown_columns:
        unknown_cols_str = ", ".join(sorted(unknown_columns))
        allowed_cols_str = ", ".join(sorted(allowed_columns))
        errors.append(f"Unknown columns in file: {unknown_cols_str}. Only these columns are allowed: {allowed_cols_str}")

    sensor_columns = {"mean", "min", "max"} & set(columns)
    if sensor_columns and sensor_columns != {"mean", "min", "max"}:
        errors.append("Columns 'mean', 'min', and 'max' must either all be present or all be absent")

    handle_errors(errors)
    return True


def handle_error(error_string: str | list[str]) -> NoReturn:
    """
    Handle an error by logging a warning and raising a HomeAssistantError.

    Args:
    ----
        error_string: One error message or a collection of error messages.

    Raises:
    ------
        HomeAssistantError: The raised exception containing the error message.

    """
    if isinstance(error_string, list):
        for error in error_string:
            _LOGGER.warning(error)
        raise AggregatedValidationError(error_string)

    _LOGGER.warning(error_string)
    raise HomeAssistantError(error_string)


def get_unit_from_row(unit_from_row: Any, statistic_id: str, *, row_number: int | None = None) -> str | None:
    """
    Get unit from the input row and normalize it.

    Handles pandas NaN, empty strings, and rejects invalid string literals.

    Args:
    ----
        unit_from_row: The unit from the imported file (could be str, NaN, None)
        statistic_id: The statistic id from the imported file
        row_number: Optional source row number for error messages

    Returns:
    -------
        str | None: Normalized unit (non-empty string or None for empty units)

    Raises:
    ------
        HomeAssistantError: If unit is invalid string literal like "nan" or "None"

    """
    # Check for pandas NaN (float) or None
    if pd.isna(unit_from_row):
        return None

    # Convert to string and strip whitespace
    unit_str = str(unit_from_row).strip()

    # Empty string becomes None
    if unit_str == "":
        return None

    # Reject invalid string literals that look like empty values
    if unit_str.lower() in ("nan", "none", "null"):
        row_text = f" at row {row_number}" if row_number is not None else ""
        handle_error(
            f"Invalid unit value{row_text}: '{unit_str}'. "
            f"If you want an empty unit, leave the cell empty. "
            f"The strings 'nan', 'None', and 'null' are not valid units. "
            f"Statistic ID: {statistic_id}."
        )

    # Return the normalized unit (non-empty string)
    return unit_str


def validate_unit_consistency(unit_series: pd.Series, statistic_id: str) -> None:
    """
    Validate that all unit values for a single statistic_id are consistent.

    Normalizes all unique unit values using get_unit_from_row() and checks
    that only one distinct unit remains. This prevents silent data corruption
    when the same statistic_id has different units across rows.

    Args:
    ----
        unit_series: pandas Series of raw unit values for a single statistic_id
        statistic_id: The statistic_id string (for error messages)

    Raises:
    ------
        HomeAssistantError: If more than one distinct normalized unit is found

    """
    normalized_units: set[str | None] = set()
    units_by_row = []
    errors = []
    for index, raw_unit in unit_series.items():
        try:
            normalized = get_unit_from_row(raw_unit, statistic_id, row_number=index + 2)
        except HomeAssistantError as err:
            errors.extend(err.errors if isinstance(err, AggregatedValidationError) else [str(err)])
            continue
        normalized_units.add(normalized)
        units_by_row.append((index + 2, normalized))

    if len(normalized_units) > 1:
        display_units = sorted(f"'{u}'" if u is not None else "'(empty)'" for u in normalized_units)
        row_numbers = sorted(row for row, _unit in units_by_row)
        errors.append(
            f"Inconsistent units for '{statistic_id}' at rows {row_numbers}: found {display_units}. All rows for the same statistic_id must have the same unit."
        )
    handle_errors(errors)


# Build reverse mapping: converter class -> unit_class string (module-level, computed once)
_CONVERTER_TO_UNIT_CLASS: dict[type, str | None] = {converter: unit_class for unit_class, converter in UNIT_CLASS_TO_UNIT_CONVERTER.items()}


def get_unit_class(unit: str | None) -> str | None:
    """
    Resolve the unit_class for a given unit of measurement.

    Uses Home Assistant's STATISTIC_UNIT_TO_UNIT_CONVERTER to find the converter
    for the unit, then reverse-maps it to the unit_class string via
    UNIT_CLASS_TO_UNIT_CONVERTER.

    Args:
    ----
        unit: The unit of measurement string (e.g., "kWh", "°C"), or None

    Returns:
    -------
        str | None: The unit_class string (e.g., "energy", "temperature"),
                    or None if the unit has no compatible converter

    """
    if unit is None:
        return None

    converter = STATISTIC_UNIT_TO_UNIT_CONVERTER.get(unit)
    if converter is None:
        return None

    return _CONVERTER_TO_UNIT_CLASS.get(converter)


def validate_delimiter(delimiter: str | None) -> str:
    r"""
    Validate and normalize a delimiter string.

    Converts None to tab character, converts literal \t to actual tab,
    and validates that the delimiter is exactly 1 character.

    Args:
    ----
        delimiter: The delimiter to validate (can be None, "\t", or a single character)

    Returns:
    -------
        str: The validated and normalized delimiter character

    Raises:
    ------
        HomeAssistantError: If the delimiter is invalid

    """
    if delimiter is None:
        # Default to tab character
        return "\t"
    if delimiter == "\\t":
        # Convert literal \t string to actual tab character
        return "\t"
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        handle_error(f"Delimiter must be exactly 1 character or \\t, got: {delimiter!r}")
    if delimiter not in {"\t", ";", ",", "|"}:
        handle_error(f"Delimiter must be one of '\\t', ';', ',' or '|', got: {delimiter!r}")
    return delimiter


def validate_file_encoding(file_path: str, expected_encoding: str = "utf-8") -> bool:
    """
    Validate that a file can be read with the expected encoding.

    Checks if the file contains valid UTF-8 (or other specified encoding) and
    detects common encoding issues that could cause problems with special characters
    like ° (degree) or ³ (superscript).

    Args:
    ----
        file_path: Path to the file to validate
        expected_encoding: Expected encoding (default: "utf-8")

    Returns:
    -------
        bool: True if the file is valid

    Raises:
    ------
        HomeAssistantError: If the file has encoding issues

    """
    try:
        with Path(file_path).open(encoding=expected_encoding, errors="strict") as f:
            # Read the entire file to detect any encoding errors
            content = f.read()

            # Check for common problematic characters that might indicate wrong encoding
            # These are replacement characters or mojibake patterns
            problematic_patterns = [
                "\ufffd",  # Unicode replacement character (�)
                "Â°",  # Common mojibake for ° when UTF-8 read as Latin-1
                "Â³",  # Common mojibake for ³ when UTF-8 read as Latin-1
            ]

            for pattern in problematic_patterns:
                if pattern in content:
                    handle_error(
                        f"File '{file_path}' contains invalid characters ('{pattern}'). "
                        f"This usually indicates the file was saved with incorrect encoding. "
                        f"Please ensure the file is saved as UTF-8 encoding. "
                        f"Common issues: degree symbol (°), superscript (³), or other special characters."
                    )

            _LOGGER.debug("File encoding validation passed for: %s", file_path)
            return True

    except UnicodeDecodeError as e:
        handle_error(
            f"File '{file_path}' has encoding errors and cannot be read as {expected_encoding}. "
            f"Error at position {e.start}: {e.reason}. "
            f"Please ensure the file is saved with UTF-8 encoding, especially if it contains "
            f"special characters like ° (degree), ³ (superscript), or other non-ASCII characters."
        )
    except OSError as e:
        handle_error(f"Cannot read file '{file_path}': {e}")

    return False


def validate_json_schema(json_data: dict) -> None:
    """
    Validate JSON import payload against expected schema using voluptuous.

    Raises a HomeAssistantError via `handle_error()` with a helpful message
    and an example if validation fails.
    """
    # Define schema for values entries: require 'datetime' and allow one or more value fields
    value_schema = vol.Schema(
        {
            vol.Required("datetime"): vol.All(str),
            vol.Optional("sum"): vol.Any(int, float),
            vol.Optional("state"): vol.Any(int, float),
            vol.Optional("min"): vol.Any(int, float),
            vol.Optional("max"): vol.Any(int, float),
            vol.Optional("mean"): vol.Any(int, float),
            vol.Optional("delta"): vol.Any(int, float),
        },
        extra=vol.PREVENT_EXTRA,
    )

    def _value_group_validator(value: dict) -> dict:
        """
        Ensure values use exactly one allowed group: sensor, counter, or delta.

        - sensor: requires all of 'min','mean','max'
        - counter: requires both 'sum' and 'state'
        - delta: requires 'delta'
        """
        # Keys other than 'datetime' are value fields
        present = {k for k in value if k != "datetime"}

        sensor_group = {"min", "mean", "max"}
        counter_group = {"sum", "state"}
        delta_group = {"delta"}

        if not present:
            _msg = "Each value must include one of: all of 'min','mean','max', or both 'sum' and 'state', or 'delta'"
            raise vol.Invalid(_msg)

        # Sensor group
        if present & sensor_group:
            if not sensor_group.issubset(present):
                _msg = "When using sensor values, all of 'min','mean','max' must be present"
                raise vol.Invalid(_msg)
            # must not include other groups
            if present - sensor_group:
                _msg = "Sensor values cannot be mixed with other value types"
                raise vol.Invalid(_msg)
            return value

        # Counter group: require both sum and state
        if counter_group.issubset(present):
            if present - counter_group:
                _msg = "Counter values (sum/state) cannot be mixed with other value types"
                raise vol.Invalid(_msg)
            return value

        # Delta group
        if "delta" in present:
            if present - delta_group:
                _msg = "Delta cannot be combined with other value types"
                raise vol.Invalid(_msg)
            return value

        _msg = "Each value must contain either all of 'min','mean','max', or both 'sum' and 'state', or 'delta'"
        raise vol.Invalid(_msg)

    # Combine base schema with the group validator
    value_entry = vol.All(value_schema, _value_group_validator)

    entity_schema = vol.Schema(
        {
            vol.Required("id"): vol.All(str),
            vol.Optional("unit"): vol.Any(str, None),
            vol.Required("values"): vol.All(list, [value_entry]),
        },
        extra=vol.PREVENT_EXTRA,
    )

    # Allow extra top-level keys (e.g., decimal, datetime_format) as service
    # calls may include additional parameters. We still prevent extra keys in
    # nested structures (entities/values).
    top_schema = vol.Schema(
        {vol.Optional("timezone_identifier"): vol.Any(str, None), vol.Required("entities"): vol.All(list, [entity_schema])},
        extra=vol.ALLOW_EXTRA,
    )

    # Voluptuous may attempt to modify mappings during validation; ensure we
    # validate against a plain dict (convert Home Assistant ReadOnlyDicts).
    try:
        plain_data = json.loads(json.dumps(json_data))
    except (TypeError, ValueError):
        # Fallback: shallow copy
        try:
            plain_data = dict(json_data)
        except TypeError:
            plain_data = json_data

    try:
        top_schema(plain_data)
    except MultipleInvalid as exc:
        # Example must match the enforced groups: use both 'sum' and 'state' for counter
        example = {
            "entities": [
                {
                    "id": "counter.my_counter",
                    "unit": "kWh",
                    "values": [{"datetime": "17.03.2024 02:00", "sum": 12.34, "state": 12.34}],
                }
            ]
        }
        try:
            example_str = json.dumps(example, indent=2)
        except (TypeError, ValueError):
            example_str = str(example)

        errors = [f"Invalid JSON import format: {error}. Example of valid payload:\n{example_str}" for error in exc.errors]
        handle_errors(errors)


def validate_filename(filename: str, config_dir: str) -> str:
    """
    Validate and normalize a filename to prevent directory traversal attacks.

    Ensures that:
    - The filename is a string
    - No absolute paths
    - No .. directory traversal sequences
    - The resolved path stays within config_dir

    Args:
    ----
        filename: The filename relative to config directory
        config_dir: The config directory path

    Returns:
    -------
        str: The full validated file path

    Raises:
    ------
        HomeAssistantError: If the filename is invalid or attempts directory traversal

    """
    if not isinstance(filename, str):
        handle_error(f"Filename must be a string, got {type(filename).__name__}")

    if not filename:
        handle_error("Filename cannot be empty")

    # Reject absolute paths
    if filename.startswith("/"):
        handle_error(f"Filename cannot be an absolute path: {filename}")

    # Reject .. sequences
    if ".." in filename:
        handle_error(f"Filename cannot contain .. directory traversal: {filename}")

    # Construct and validate the full path
    config_path = Path(config_dir).resolve()
    file_path = (config_path / filename).resolve()

    # Ensure the resolved path is within the config directory
    try:
        file_path.relative_to(config_path)
    except ValueError:
        handle_error(f"Filename would resolve outside config directory: {filename}")

    return str(file_path)


def format_datetime(dt_obj: dt.datetime | float, timezone: zoneinfo.ZoneInfo, format_str: str) -> str:
    """
    Format a datetime object to string in specified timezone and format.

    Args:
         dt_obj: Datetime object (may be UTC or already localized) or Unix timestamp (float/int)
         timezone: Target timezone
         format_str: Format string

    Returns:
         str: Formatted datetime string

    """
    # Handle Unix timestamp (float or int) from recorder API
    if isinstance(dt_obj, (float, int)):
        dt_obj = dt.datetime.fromtimestamp(dt_obj, tz=dt.UTC)

    # At this point, dt_obj is guaranteed to be a datetime
    if not isinstance(dt_obj, dt.datetime):
        # This should never happen, but satisfies type checker
        msg = f"Expected datetime object, got {type(dt_obj)}"
        raise HomeAssistantError(msg)

    if dt_obj.tzinfo is None:
        # Assume UTC if naive
        dt_obj = dt_obj.replace(tzinfo=zoneinfo.ZoneInfo("UTC"))

    # Convert to target timezone
    local_dt = dt_obj.astimezone(timezone)

    return local_dt.strftime(format_str)


def format_decimal(value: float | None, *, use_comma: bool = False) -> str:
    """
    Format a numeric value with specified decimal separator.

    Handles numeric values including min, max, mean, sum, state, and delta values.

    Args:
         value: Numeric value to format
         use_comma: Use comma (True) or dot (False) as decimal separator

    Returns:
         str: Formatted number string

    """
    if value is None:
        return ""

    formatted = f"{float(value):.10g}"  # Avoid scientific notation, remove trailing zeros

    if use_comma:
        formatted = formatted.replace(".", ",")

    return formatted


def validate_timestamps_vectorized(df: pd.DataFrame) -> None:
    """
    Validate all timestamps in DataFrame are full hours (vectorized).

    Args:
    ----
        df: DataFrame with 'start' column containing datetime objects with timezone

    Raises:
    ------
        HomeAssistantError: If any timestamp is not a full hour

    """
    # Check if any timestamp has non-zero minutes or seconds
    start_series: pd.Series[pd.Timestamp] = df["start"]  # type: ignore[assignment]
    invalid_times = start_series.notna() & ((start_series.dt.minute != 0) | (start_series.dt.second != 0))

    if invalid_times.any():
        errors = [
            f"Invalid timestamp at row {idx + 2}: {df.loc[idx, 'start']}. The timestamp must be a full hour." for idx in invalid_times[invalid_times].index
        ]
        handle_errors(errors)


def validate_floats_vectorized(df: pd.DataFrame, columns: list[str]) -> None:
    """
    Validate all float values in specified columns (vectorized).

    Args:
    ----
        df: DataFrame to validate
        columns: List of column names to validate as floats

    Raises:
    ------
        HomeAssistantError: If any value is NaN or cannot be converted to float

    """
    errors = []
    for col in columns:
        if col not in df.columns:
            continue

        for idx, value in df[col].items():
            if pd.isna(value):
                errors.append(
                    f"Invalid float value in column '{col}' at row {idx + 2}: NaN/empty value not allowed. Check for missing or empty values in your data."
                )
                continue
            try:
                numeric_value = float(value)
            except (ValueError, TypeError):
                errors.append(f"Invalid float value in column '{col}' at row {idx + 2}: {value}. Check the decimal separator.")
            else:
                if pd.isna(numeric_value):
                    errors.append(
                        f"Invalid float value in column '{col}' at row {idx + 2}: NaN/empty value not allowed. Check for missing or empty values in your data."
                    )
    handle_errors(errors)


def validate_min_max_mean_vectorized(df: pd.DataFrame) -> None:
    """
    Validate min <= mean <= max constraint for all rows (vectorized).

    Args:
    ----
        df: DataFrame with 'min', 'max', and 'mean' columns

    Raises:
    ------
        HomeAssistantError: If constraint is violated for any row

    """
    # Vectorized check: min <= mean <= max
    invalid_mmm = ~((df["min"] <= df["mean"]) & (df["mean"] <= df["max"]))

    if invalid_mmm.any():
        errors = []
        for idx in invalid_mmm[invalid_mmm].index:
            row = df.loc[idx]
            errors.append(f"Invalid values at row {idx + 2}: min: {row['min']}, max: {row['max']}, mean: {row['mean']}, mean must be between min and max.")
        handle_errors(errors)
