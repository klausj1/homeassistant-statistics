"""Consts for import_statistics integration."""

DOMAIN = "import_statistics"

ATTR_FILENAME = "filename"
ATTR_TIMEZONE_IDENTIFIER = "timezone_identifier"
ATTR_DELIMITER = "delimiter"
ATTR_DECIMAL = "decimal"
ATTR_DATETIME_FORMAT = "datetime_format"
ATTR_START_TIME = "start_time"
ATTR_END_TIME = "end_time"
ATTR_ENTITIES = "entities"
ATTR_DELTA = "delta"
ATTR_SPLIT_BY = "split_by"
ATTR_COUNTER_FIELDS = "counter_fields"
ATTR_COUNTER_MODE = "counter_mode"
ATTR_IGNORE_UNKNOWN_ENTITIES = "ignore_unknown_entities"
ATTR_AGGREGATE_TO_HOURS = "aggregate_to_hours"
ATTR_ALLOW_FUTURE_TIMESTAMPS = "allow_future_timestamps"

VALID_COUNTER_MODES = {"strict", "sum", "delta"}

TESTFILEPATHS = "tests/testfiles/"

DATETIME_DEFAULT_FORMAT = "%d.%m.%Y %H:%M"
DATETIME_INPUT_FORMAT = "%Y-%m-%d %H:%M:%S"
