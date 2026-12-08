# Import Statistics Integration

A Home Assistant custom integration to import and export long-term statistics from CSV, TSV, or JSON files.

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)
[![Community Forum][forum-shield]][forum]

> **Note:** This integration provides actions only (no entities or dashboard cards). You call its actions from Developer Tools or automations.

## Quick Links

- [Installation](#installation) | [Importing](#importing-statistics) | [Mixed Import](#mixed-import) | [Exporting](#exporting-statistics) | [Transfer to another HA database](#exporting-from-one-home-assistant-database-and-importing-into-another) | [Inventory](#exporting-statistics-inventory) | [Troubleshooting Tips](./docs/user/troubleshooting-tips.md)
- [Counter Statistics Explained](./docs/user/counters.md#understanding-counter-statistics-sumstate) | [Delta Import](./docs/user/counters.md#delta-import) | [Inventory Categories](./docs/user/export_inventory_categories.md)
- [Debug Logging Guide](./docs/user/debug-logging.md) - How to enable debug logs for troubleshooting

This is the user guide. If you are a developer, check the [Developer Documentation](./docs/dev/README.md).

## Requirements

- Home Assistant 2026.1.0 or newer

## Installation

### Option 1: HACS (Recommended)

1. Install via HACS, or click: [![Open HACS Repository][hacs-repo-badge]][hacs-repo]
2. Restart Home Assistant
3. Add the integration: [![Add Integration][config-flow-badge]][config-flow]

### Option 2: Manual

1. Download all files from `custom_components/import_statistics/` in this repository
2. Copy them to `<config>/custom_components/import_statistics/` (create folders if needed)
3. Add `import_statistics:` to your `configuration.yaml`
4. Restart Home Assistant

## Available Actions

All actions can be called via the home assistant actions UI.

Import from JSON can also be called via REST API (e.g. curl). JSON import does not support import from a JSON file directly, it must be part of the Yaml configuration, see [Import from JSON](#import-from-json).

| Action                                | Description                                    |
| ------------------------------------- | ---------------------------------------------- |
| `import_statistics.import_from_file`  | Import statistics from a CSV/TSV file          |
| `import_statistics.import_from_json`  | Import statistics from JSON                    |
| `import_statistics.export_statistics` | Export statistics to CSV/TSV or JSON           |
| `import_statistics.export_inventory`  | Export metadata inventory of all statistics    |

> As this integration uses database-independent methods, it works with all databases supported by Home Assistant.

---

## Importing Statistics

Import your statistics from CSV, TSV, or JSON files to populate or update Home Assistant's long-term statistics database.

> You cannot import a JSON file directly. You have to provide the JSON data as part of the Yaml configuration in the action UI, see [Import from JSON](#import-from-json).

### How to Import

1. Copy your file to your Home Assistant config folder
2. Go to **Developer Tools → Actions**
3. Select `import_statistics: import_from_file`
4. Fill in the settings (from the UI or YAML)
5. Click `perform action` to start the import.

### Settings Description

> `filename`, `delimiter`, `decimal`, and `datetime_format` are file-format settings for CSV/TSV imports. JSON input uses the structure described in [Import from JSON](#import-from-json). `timezone_identifier`, `counter_mode`, `ignore_unknown_entities`, `aggregate_to_hours`, and `allow_future_timestamps` can be used with either format.

- **`filename` (required)**
  - Input file name (relative to Home Assistant config directory).
  - Supported:
    - `.csv` or `.tsv` for CSV/TSV import
- **`delimiter` (optional)**
  - Delimiter between columns for CSV/TSV import.
  - If omitted, it is inferred from the filename extension:
    - `.csv` uses comma (`,`) by default
    - `.tsv` uses tab (`\t`) by default
  - Options: `\t` (tab), `;` (semicolon), `,` (comma), `|` (pipe), or custom value.
- **`decimal` (required, default: `"."`)**
  - Decimal separator character: `"."` for dot or `","` for comma.
- **`datetime_format` (optional, default: `%d.%m.%Y %H:%M`)**
  - Input format of the `datetime` strings in the file.
  - Default: `DD.MM.YYYY HH:MM` (e.g., `17.03.2024 02:00`)
  - Common formats: `%d.%m.%Y %H:%M`, `%Y.%m.%d %H:%M`, `%Y-%m-%d %H:%M`, `%m/%d/%Y %H:%M`, `%d/%m/%Y %H:%M`
- **`timezone_identifier` (optional)**
  - Defaults to Home Assistant's configured timezone if omitted. Typically can be left empty.
  - Timezone identifier (check pytz timezones or <https://en.wikipedia.org/wiki/List_of_tz_database_time_zones>).
- **`counter_mode` (optional, default: `strict`)**
  - `strict`: reject counter imports when both `sum`/`state` and `delta` columns are supplied. This is the default.
  - `sum`: import counter values from `sum`/`state`, ignoring `delta`.
  - `delta`: import counter values from `delta`, ignoring `sum`/`state`.
  - This setting affects counter rows only; measurement rows are imported normally. Use `sum` or `delta` when importing an export that contains both counter representations.
- **`ignore_unknown_entities` (optional, default: `false`)**
  - When `true`, skip recorder statistics whose entities do not exist on this Home Assistant instance. The skipped statistic IDs are included in the action response and written to a CSV report. This does not create missing entities.
- **`aggregate_to_hours` (optional, default: `false`)**
  - When `true`, rows with sub-hourly timestamps (for example 15- or 30-minute values from a utility or smart meter export) are combined into one row per statistic and hour before the import:
    - `delta`: values within the hour are summed.
    - `mean` / `min` / `max`: hourly average of `mean`, minimum of `min`, maximum of `max`.
    - Statistics with `sum` / `state` values are cumulative readings and are **not** changed; their timestamps must still be full hours.
  - Timestamps are interpreted in the specified timezone, as for any import. Each value is added to the full hour it falls in, so 10:00, 10:15, 10:30 and 10:45 become 10:00.
  - On the night daylight saving time ends, the repeated local hour (for example 02:00–03:00 twice) stays two separate hours instead of being merged.
  - Hours with fewer values than the statistic's usual interval implies (for example 3 of 4 quarter-hours) are still imported and are listed in `aggregation_warnings` in the action response. Duplicate timestamps are rejected.
  - Example files: [15-minute counter deltas](./assets/delta_15min.tsv), [30-minute measurements (min/max/mean)](./assets/min_max_mean_30min.tsv).
- **`allow_future_timestamps` (optional, default: `false`)**
  - When `false`, the newest timestamp must be at least 65 minutes old (rounded down to the hour) to avoid Home Assistant recorder database issues.
  - Set to `true` to bypass this check for either file or JSON imports. This may lead to issues with the Home Assistant database, see e.g. [#154](https://github.com/klausj1/homeassistant-statistics/issues/154), [https://github.com/home-assistant/core/issues/178569](https://github.com/home-assistant/core/issues/178569)

> **Important:** Input files **must** contain a `unit` column with the unit of measurement for each statistic. For existing statistics, the unit in the input file must match the unit already stored in Home Assistant's database, otherwise the import will fail with an error.
>
> **Note:** Timestamps must be full hours (minutes must be `:00`), unless `aggregate_to_hours` is enabled. Timestamps are interpreted in the specified timezone.
>
> **Performance note**: Importing large datasets may take time as the operation is synchronous. The action completes when all data is saved into the database.

#### Example using the UI

![import from file](assets/service_import_ui.png)

> Import from JSON cannot be used with the UI mode, only via YAML mode.

#### Examples using YAML

##### Import from TSV file

```yaml
action: import_statistics.import_from_file
data:
  filename: my_statistics.tsv
  delimiter: \t
  decimal: "."
```

##### Import from CSV file with custom format

```yaml
action: import_statistics.import_from_file
data:
  filename: my_statistics.csv
  delimiter: ","
  decimal: "."
  datetime_format: "%Y-%m-%d %H:%M"
  timezone_identifier: "Europe/Vienna"
```

##### Import 15-minute meter data as hourly values

```yaml
action: import_statistics.import_from_file
data:
  filename: smart_meter_15min.csv
  delimiter: ";"
  decimal: ","
  aggregate_to_hours: true
```

With a file like this, the four quarter-hour `delta` values of each hour are summed into one hourly value:

```csv
statistic_id;start;unit;delta
sensor.grid_import;01.01.2026 00:00;kWh;0,12
sensor.grid_import;01.01.2026 00:15;kWh;0,10
sensor.grid_import;01.01.2026 00:30;kWh;0,09
sensor.grid_import;01.01.2026 00:45;kWh;0,11
```

##### Import from JSON

> You have to provide the JSON data as part of the Yaml configuration, not as separate file.

```yaml
action: import_statistics.import_from_json
data: |
  {
    "timezone_identifier": "America/Los_Angeles",
    "entities": [
      {
        "id": "sensor:finance_test",
        "unit": "$",
        "values": [
          {"min": 10.0, "max": 12.0, "mean": 11.0, "datetime": "13.06.2026 00:00"},
          {"min": 20.0, "max": 22.0, "mean": 21.0, "datetime": "14.06.2026 00:00"},
          {"min": 30.0, "max": 32.0, "mean": 31.0, "datetime": "15.06.2026 00:00"}
        ]
      },
      {
        "id": "sensor:counter_test",
        "unit": "kWh",
        "values": [
          {"sum": 10.0, "state": 12.0, "datetime": "13.05.2026 00:00"},
          {"sum": 20.0, "state": 22.0, "datetime": "14.05.2026 00:00"}
        ]
      }
    ]
  }
```

### File Format Requirements

Your file can contain one or both types of statistics:

- **Measurements (state_class == measurement or measurement_angle)** (temperature, humidity, direction, etc.): columns `min`, `max`, `mean`
- **Counters (state_class == total or total_increasing)** (energy, water meters, etc.): columns `sum`, `state` (or `delta`)
- **Mixed files**: A single file can contain both measurement and counter rows (see [Mixed Import](#mixed-import) below), including delta counters.

> **Before importing counters, make sure to read** [Understanding counter statistics in Home Assistant](./docs/user/counters.md)
> For importing counters, it is **recommended to use the import with the delta column** instead of importing sum/state, see [Delta Import](./docs/user/counters.md#delta-import)

Example files:

- [Measurements (min/max/mean)](./assets/min_max_mean.tsv)
- [Counters (sum/state)](./assets/state_sum.tsv)
- [Counters (delta)](./assets/delta.tsv)
- [Counters (delta), 15-minute values for `aggregate_to_hours`](./assets/delta_15min.tsv)
- [Measurements (min/max/mean), 30-minute values for `aggregate_to_hours`](./assets/min_max_mean_30min.tsv)

#### Required Columns

Only these columns are accepted (unknown columns cause an error):

| Column               | Required          | Description                                          |
| -------------------- | ----------------- | ---------------------------------------------------- |
| `statistic_id`       | Yes               | The entity identifier                                |
| `start`              | Yes               | Timestamp                                            |
| `unit`               | Sometimes         | Required for external statistics                     |
| `min`, `max`, `mean` | For measurements  | Can coexist with counter columns in mixed files      |
| `sum`, `state`       | For counters      | Can coexist with measurement columns in mixed files  |
| `delta`              | For counters      | Alternative to sum/state; select `counter_mode: delta` when both representations are present |

#### Statistic ID Format

| Type         | Format                   | Example                  | When to use                                |
| ------------ | ------------------------ | ------------------------ | ------------------------------------------ |
| **Internal** | `domain.name` (with `.`) | `sensor.temperature`     | For existing Home Assistant entities       |
| **External** | `domain:name` (with `:`) | `sensor:imported_energy` | For external (custom/synthetic) statistics |

> Internal statistics must match an existing entity.

#### File Encoding

- **Encoding**: UTF-8 (required for special characters like m³ or °C)
- **Delimiter**: Tab (default), comma, semicolon, or pipe
- **Decimal separator**: `.` (default) or `,`

### Import Behavior

- **Overwrites existing data**: Importing the same timestamps replaces old values
- **Gaps are preserved**: Missing hours will show as gaps in graphs
- **Synchronous operation**: The action completes when all data is saved into the database. This can take a longer time for large input data
- **Validation errors**: Shown directly in the UI; check logs if import fails silently

> If importing does not work and you do not get an error directly in the GUI, but there is an error in the Home Assistant logs, then this is a bug. This happens if the integration misses some checks, which lead to import errors later. Please create an issue.

### Service Responses

Import actions return the number of hourly statistic records submitted successfully, along with counts of statistics by import status: `entities_with_new_data`, `entities_with_existing_data` and `entities_without_any_data`. If `ignore_unknown_entities: true` is enabled, the response also includes the skipped row count and the IDs of skipped entities. If `aggregate_to_hours: true` is enabled, the response also includes `aggregation_warnings`, a list of hours that had missing values (empty when every hour was complete).

Import response:

```json
{
  "imported_rows": 24,
  "entities_with_new_data": 2,
  "entities_with_existing_data": 1,
  "entities_without_any_data": 0,
  "skipped_values": 3,
  "skipped_statistics": ["sensor.retired_meter"]
}
```

Export actions can also return a concise count when a response is requested:

The export response is `{"exported_values": 24}`. For `split_by`, this is the total number of values across the generated files, with each statistic counted once.

When import validation fails, the action raises an error containing the first validation error. If multiple errors are found, all errors are written as plain text to `import_errors.log` in the Home Assistant config folder; each logged message starts with its source row number. Imports validate available rows and entities before writing, so a failed import does not write statistics.

Export validation failures are returned as `failed: true` with an `errors` list.

### Data Validation

The integration performs strict validation on all import data:

- **All rows must be valid** - If any row contains invalid data, the entire import fails without writing data
- **Aggregated error messages** - The raised error reports the first validation error; when more errors are found, `import_errors.log` lists them all with source row numbers
- **No partial imports** - Either all data is imported successfully, or none of it is
- **Common validation errors**:
  - Invalid timestamp format or non-full-hour timestamps
  - Invalid numeric values (non-numeric strings, NaN, empty values)
  - Constraint violations (e.g., min > max for measurement data)
  - Missing required columns
  - Inconsistent units for the same `statistic_id` across rows in the import file

This strict validation ensures data integrity and helps you identify and fix data quality issues immediately.

### JSON Import

You can import data via JSON, either through the UI or the Home Assistant API. The JSON payload is validated using the same rules as the CSV/TSV import path, including required fields, unit checks, timestamp validation, and delta processing.

The top-level JSON object accepts an optional `timezone_identifier` field and a required `entities` array. Each entity entry must contain:

- `id`: statistic id or entity id
- `unit`: unit of measurement for that entity
- `values`: list of hourly data points

Each value object must contain a `datetime` field and then uses one of the supported value formats:

- measurement data: `min`, `max`, `mean`
- counter data: `sum`, `state`
- delta data: `delta`

For delta imports, the JSON payload uses the same `delta` column logic as CSV/TSV files: values are treated as hourly deltas and converted to the required sum/state values using a database reference. This makes JSON import consistent with the other import formats instead of treating JSON as a separate special case.

Example format: [state_sum.json](./assets/state_sum.json)

**Measurement example:**

```bash
curl -X POST "http://<your-ha-url>:8123/api/services/import_statistics/import_from_json" \
  -H "Authorization: Bearer <long_lived_access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "timezone_identifier": "America/Los_Angeles",
    "entities": [
      {
        "id": "sensor:finance_test",
        "unit": "$",
        "values": [
          {"min": 10.0, "max": 12.0, "mean": 11.0, "datetime": "13.06.2026 00:00"},
          {"min": 20.0, "max": 22.0, "mean": 21.0, "datetime": "14.06.2026 00:00"},
          {"min": 30.0, "max": 32.0, "mean": 31.0, "datetime": "15.06.2026 00:00"}
        ]
      }
    ]
  }'
```

**Delta example:**

```json
{
  "timezone_identifier": "Europe/Vienna",
  "entities": [
    {
      "id": "counter.energy",
      "unit": "kWh",
      "values": [
        {"datetime": "01.01.2024 00:00", "delta": 10.5},
        {"datetime": "01.01.2024 01:00", "delta": 5.2},
        {"datetime": "01.01.2024 02:00", "delta": 3.1}
      ]
    }
  ]
}
```

> You need a long_lived_access_token. Get it in the Home Assistant UI, under your profile/security.
>
> For local testing, `http://localhost:8123` is often the simplest endpoint. If you use HTTPS, make sure your Home Assistant instance is configured with a valid certificate; otherwise you may see TLS errors such as `packet too long`.

### Mixed Import

Since v5.1.0, a single file can contain **both measurement and counter statistics**. This is useful when you want to import data for different types of sensors in one operation.

#### Rules for Mixed Files

- Each `statistic_id` must be consistently one type — a single entity cannot have measurement values in some rows and counter values in others
- Measurement rows provide `min`, `max`, `mean` and leave `sum`/`state` empty
- Counter rows provide `sum`/`state` and leave `min`/`max`/`mean` empty
- Measurement and counter rows can coexist, including when counter rows use `delta`
- No new service parameters are needed; the same `import_from_file` and `import_from_json` actions work as before

#### Mixed CSV/TSV Example

<!-- markdownlint-disable MD010 -->

```tsv
statistic_id	start	unit	mean	min	max	sum	state
sensor.temperature	01.01.2024 00:00	°C	20.5	18.0	23.0
sensor.temperature	01.01.2024 01:00	°C	21.0	19.0	24.0
sensor.energy	01.01.2024 00:00	kWh			100.5	100.5
sensor.energy	01.01.2024 01:00	kWh			105.2	105.2
```
<!-- markdownlint-enable MD010 -->

> Measurement rows (`sensor.temperature`) have values in `mean`/`min`/`max` with empty `sum`/`state`. Counter rows (`sensor.energy`) have values in `sum`/`state` with empty `mean`/`min`/`max`.

#### Mixed JSON Example

```json
{
  "timezone_identifier": "Europe/Vienna",
  "entities": [
    {
      "id": "sensor.temperature",
      "unit": "°C",
      "values": [
        {"datetime": "01.01.2024 00:00", "mean": 20.5, "min": 18.0, "max": 23.0},
        {"datetime": "01.01.2024 01:00", "mean": 21.0, "min": 19.0, "max": 24.0}
      ]
    },
    {
      "id": "sensor.energy",
      "unit": "kWh",
      "values": [
        {"datetime": "01.01.2024 00:00", "sum": 100.5, "state": 100.5},
        {"datetime": "01.01.2024 01:00", "sum": 105.2, "state": 105.2}
      ]
    }
  ]
}
```

> In JSON format, the top-level object contains `timezone_identifier` and an `entities` array. Each entity object specifies its own fields — sensor entities use `mean`/`min`/`max`, counter entities use `sum`/`state` or `delta`. Use `counter_mode` when both counter representations are supplied.

---

## Exporting Statistics

Export your statistics to a file e.g. for backup, analysis, preparing a counter import with delta, or transfer to another Home Assistant instance.

### How to Export

1. Go to **Developer Tools → Actions**
2. Select `import_statistics: export_statistics`
3. Fill in the settings (from the UI or YAML)
4. Click `perform action` to start the export.

### Settings Description

- **`filename` (required)**
  - Output file name (relative to Home Assistant config directory).
  - Supported:
    - `.json` for JSON export
    - `.csv` or `.tsv` for TSV/CSV export
- **`entities` (optional)**
  - List of statistic IDs or entity IDs to export. Make sure to use a YAML list with `-`
  - Leave empty to export all available statistics.
  - Supports wildcard patterns using `*` (glob matching) inside an entry:
    - `sensor.paris_*` (prefix)
    - `sensor.*_temperature` (suffix)
    - `sensor.*temp*` (contains)
  - Constraints:
    - `*` alone is not allowed
    - Broad patterns like `sensor.*` / `sensor:*` must not be mixed with other entries (omit `entities` to export all)
- **`start_time` (optional)**
  - Start of the export range format: `%Y-%m-%d %H:%M:%S` ( `YYYY-MM-DD HH:MM:SS` ). Make sure you use quotes around the string.
  - Must be a full hour (`MM:SS` must be `00:00`).
  - If omitted, export starts from the earliest available long-term (hourly) statistic.
- **`end_time` (optional)**
  - End of the export range format: `%Y-%m-%d %H:%M:%S` ( `YYYY-MM-DD HH:MM:SS` ). Make sure you use quotes around the string.
  - Must be a full hour (`MM:SS` must be `00:00`).
  - If omitted, export ends at the most recent available long-term (hourly) statistic.
- **`timezone_identifier` (optional)**
  - Defaults to Home Assistant's configured timezone if omitted. Typically can be left empty.
  - Timezone identifier (check pytz timezones or <https://en.wikipedia.org/wiki/List_of_tz_database_time_zones>).
- **`datetime_format` (optional, default: `%d.%m.%Y %H:%M`)**
  - Output format of the `datetime` strings in the exported file.
- **`delimiter` (optional)**
  - Delimiter between columns for TSV/CSV export.
  - If omitted, it is inferred from the filename extension:
    - `.csv` uses comma (`,`) by default
    - `.tsv` uses tab (`\t`) by default
- **`decimal` (required, default: `"."`)**
  - Decimal separator character: `"."` for dot or `","` for comma.
- **`split_by` (optional, default: `none`)**
  - Split output into multiple files by statistic type:
    - `none`: default; write a single combined file
    - `measurement`: write only measurements statistics (mean/min/max)
    - `counter`: write only counter statistics (sum/state/delta)
    - `both`: write both files
  - Output files use suffixes `_measurements` and `_counters` before the extension.
- **`counter_fields` (optional, default: `both`)**
  - Controls which counter columns are written in **CSV/TSV** exports:
    - `both`: include `state`, `sum`, and `delta`
    - `sum`: include `state` and `sum`
    - `delta`: include `delta` only
  - **Limitation**: this option is ignored for JSON export.

> **Note:** If you omit `start_time`/`end_time`, the action will auto-detect the time range from the recorder.
> This requires long-term (hourly) statistics to exist. On new Home Assistant instances you may only have short-term statistics at first;
> in that case, wait until long-term statistics are generated, or provide explicit `start_time` and `end_time`.
>
> **Performance note**: Exporting all statistics from large databases (450k+ records) may take 30-60 seconds depending on hardware.

#### Example using the UI

![export to file](assets/service_export_ui.png)

#### Examples using YAML

##### Export selected entities

```yaml
action: import_statistics.export_statistics
data:
  filename: exported_statistics.tsv
  entities:
    - sensor.temperature
    - sensor.energy_consumption
    - sensor:ext_value
  start_time: "2025-12-22 12:00:00"
  end_time: "2025-12-25 12:00:00"
  delimiter: \t
  decimal: "."
  # timezone_identifier: Europe/Vienna  # Optional - defaults to HA timezone
```

##### Export using wildcard patterns

```yaml
action: import_statistics.export_statistics
data:
  filename: temperatures.tsv
  entities:
    - sensor.*_temperature
  start_time: "2025-12-22 00:00:00"
  end_time: "2025-12-23 00:00:00"
  delimiter: \t
  decimal: "."
```

##### Export all statistics

```yaml
action: import_statistics.export_statistics
data:
  filename: exported_statistics.tsv
  delimiter: \t
  decimal: "."
```

##### Export all statistics into separate files (measurements + counters)

```yaml
action: import_statistics.export_statistics
data:
  filename: exported_statistics.tsv
  split_by: both
  delimiter: \t
  decimal: "."
```

##### Export only measurements

```yaml
action: import_statistics.export_statistics
data:
  filename: exported_statistics.tsv
  entities:
    - sensor.temperature
    - sensor.energy_consumption
  start_time: "2025-12-22 00:00:00"
  end_time: "2025-12-23 00:00:00"
  split_by: measurements
  delimiter: \t
  decimal: "."
```

### Export Output

The exported file contains:

| For Measurements     | For Counters            |
| -------------------- | ----------------------- |
| `min`, `max`, `mean` | `sum`, `state`, `delta` |

> **Note:** You can export measurements and counters together, including all counter fields. When both `sum`/`state` and `delta` are present, set `counter_mode` to `sum` or `delta` on import; the default `strict` mode rejects this conflict. See [transferring statistics to another Home Assistant database](#exporting-from-one-home-assistant-database-and-importing-into-another).

---

## Exporting from One Home Assistant Database and Importing into Another

Use this workflow to migrate or copy long-term statistics between Home Assistant instances. The target instance must have the recorder entities for imported internal statistic IDs. If some source entities do not exist on the target, `ignore_unknown_entities: true` skips those recorder statistics; it does not create the entities.

For a target database without existing counter history, export `sum`/`state` and import with `counter_mode: sum`. These are absolute counter values and do not require a reference record in the target database. This is especially important when the target is new: importing deltas requires an existing target-side statistic to anchor the conversion.

### Export from the source instance

```yaml
action: import_statistics.export_statistics
data:
  filename: statistics_for_migration.tsv
  split_by: both
  counter_fields: sum
  delimiter: \t
  decimal: "."
```

This writes one mixed file with the measurement and counter rows. To create separate measurement and counter files instead, add `split_by: both`; the output files use `_measurements` and `_counters` suffixes. To preserve both counter representations, use `counter_fields: both`; then explicitly choose `sum` or `delta` when importing because the default `strict` mode rejects both representations in one counter import.

Copy the exported files into the target instance's Home Assistant config directory.

### Import on the target instance

Import each file using `import_from_file`. For a combined mixed file, the same setting applies to its counter rows; measurement rows are unaffected.

```yaml
action: import_statistics.import_from_file
data:
  filename: statistics_for_migration.tsv
  counter_mode: sum
  delimiter: \t
  decimal: "."
```

`counter_mode: sum` imports the counters' `sum`/`state` columns and ignores `delta`; the measurement rows in the same file are still imported. You can omit `counter_mode` here because `strict` is the default and this export contains only one counter representation.

If some recorder entities are intentionally absent on the target, add:

```yaml
  ignore_unknown_entities: true
```

The skipped statistic IDs are reported in the action response and written to a generated CSV file in the config folder. If you choose `counter_mode: delta` instead, the target database must already contain a suitable statistic reference for every imported counter. See [Delta Import](./docs/user/counters.md#delta-import) for the reference requirements.

---

## Exporting Statistics Inventory

Export a metadata-only inventory of all long-term statistics. This is useful for:

- **Migration planning**: Compare statistics between old and new Home Assistant instances
- **Database analysis**: Understand what statistics exist and their sizes
- **Cleanup**: Identify deleted or orphaned statistics

### How to Export Inventory

1. Go to **Developer Tools → Actions**
2. Select `import_statistics: export_inventory`
3. Fill in the settings (from the UI or YAML)
4. Click `perform action` to start the export.

### Settings Description

- **`filename` (required)**
  - Output file name (relative to Home Assistant config directory).
  - Use `.tsv` or `.csv` extension.
- **`delimiter` (optional)**
  - Delimiter between columns.
  - If omitted, it is inferred from the filename extension:
    - `.csv` uses comma (`,`) by default
    - `.tsv` uses tab (`\t`) by default
- **`timezone_identifier` (optional)**
  - Defaults to Home Assistant's configured timezone if omitted.
  - Used for formatting `first_seen` and `last_seen` timestamps.

### Example YAML

```yaml
action: import_statistics.export_inventory
data:
  filename: statistics_inventory.csv
```

### Inventory Output

- Export creates **two files** using the same base name:
  - `<filename>.csv` or `<filename>.tsv`: table only (one row per statistic, no summary block)
  - `<filename>.txt`: summary only

- Example: if `filename: inventory.csv`, outputs are:
  - `inventory.csv` (table)
  - `inventory.txt` (summary)

- Summary file content:

```text
Total statistics: 257
Measurements: 194
Counters: 63
Total samples: 5038317
Global start: 2022-01-09 16:00:00
Global end: 2026-02-12 13:00:00
Active statistics: 224
Orphan statistics: 7
Deleted statistics: 26
External statistics: 0
```

- Table file content (one row per statistic):

| statistic_id | unit_of_measurement | source | category | type | samples_count | first_seen | last_seen | days_span |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sensor.button_master_power | % | recorder | Active | Measurement | 32949 | 2/12/2022 10:00 | 2/12/2026 13:00 | 1461.1 |
| sensor.disk_free | GiB | recorder | Active | Measurement | 35876 | 1/9/2022 16:00 | 2/12/2026 13:00 | 1494.9 |
| sensor.disk_use | GiB | recorder | Active | Measurement | 35876 | 1/9/2022 16:00 | 2/12/2026 13:00 | 1494.9 |
| sensor.disk_use_percent | % | recorder | Active | Measurement | 35876 | 1/9/2022 16:00 | 2/12/2026 13:00 | 1494.9 |
| sensor.e3_tcu10_x07_buffer_main_temperature | °C | recorder | Active | Measurement | 20326 | 9/29/2023 10:00 | 2/12/2026 13:00 | 867.2 |
| sensor.e3_tcu10_x07_compressor_hours | h | recorder | Active | Counter | 17638 | 1/20/2024 21:00 | 2/12/2026 13:00 | 753.7 |
| sensor.e3_tcu10_x07_compressor_starts |  | recorder | Active | Counter | 17638 | 1/20/2024 21:00 | 2/12/2026 13:00 | 753.7 |

#### Table Columns

| Column | Description |
| ------ | ----------- |
| `statistic_id` | The statistic ID (e.g., `sensor.temperature`) |
| `unit_of_measurement` | Unit (e.g., `°C`, `kWh`) |
| `source` | Source of the statistic (e.g., `recorder`) |
| `category` | Classification: `Active`, `Orphan`, `Deleted`, or `External` |
| `type` | `Measurement` (has mean/min/max) or `Counter` (has sum) |
| `samples_count` | Number of long-term (hourly) samples |
| `first_seen` | Timestamp of earliest sample |
| `last_seen` | Timestamp of most recent sample |
| `days_span` | Number of days covered by samples |

#### Category Classification

Category classification is based on the Home Assistant entity registry and does not use `states_meta`.

- **Active**: `statistic_id` exists in the entity registry active entities (`core.entity_registry.entities`).
- **Orphan**: `statistic_id` exists in the entity registry deleted entities (`core.entity_registry.deleted_entities`) and has a non-null `orphaned_timestamp`.
- **Deleted**:
  - `statistic_id` exists in `core.entity_registry.deleted_entities` and has a null/missing `orphaned_timestamp`, or
  - `statistic_id` is not found in the entity registry at all (neither active nor deleted).
- **External**: Statistic is external (either `source != "recorder"` or `statistic_id` uses the `domain:name` format with `:`).

For more details, see [Export Inventory Categories](./docs/user/export_inventory_categories.md).

---

## Best Practices

### Importing counters (state_class `total / total_increasing`)

- Import `delta`, not `sum` and `state`
- Export first
- Modify the exported file
- Import

See [Delta Import](./docs/user/counters.md#delta-import)

### Testing and Validation

- Always make a backup before importing
  - Consider using the export functionality for backup as well
- Test with a small dataset first (10-20 rows)
- Create a test entity for initial imports
- Verify data in History graph before checking Energy Dashboard
- Enable debug logging to see detailed error messages (see [Debug Logging Guide](./docs/user/debug-logging.md))
- Existing values can be overwritten - use this to correct mistakes

### Data Preparation

- Use Excel, Google Sheets or similar to prepare the data
- Verify column headers match exactly
- Check for consistent data types in each column
- Check for consistent usage of delimiters
- Validate timestamps are full hours

---

## Troubleshooting

For troubleshooting tips, see [Troubleshooting Tips for Import Statistics Integration](./docs/user/troubleshooting-tips.md).

---

## Additional Resources

- **[Community Guide: Loading, Manipulating, and Recovering Statistics](https://community.home-assistant.io/t/loading-manipulating-recovering-and-moving-long-term-statistics-in-home-assistant/953802)** — Detailed examples for fixing historical data (thanks to Geoffrey!)
- **[Jeedom Migration Guide](./misc/jeedom.md)** — How to import statistics from Jeedom

---

[commits-shield]: https://img.shields.io/github/commit-activity/y/klausj1/homeassistant-statistics.svg
[commits]: https://github.com/klausj1/homeassistant-statistics/commits/main
[forum-shield]: https://img.shields.io/badge/community-forum-brightgreen.svg
[forum]: https://community.home-assistant.io/t/custom-integration-to-import-long-term-statistics-from-a-file-like-csv-or-tsv
[license-shield]: https://img.shields.io/github/license/klausj1/homeassistant-statistics.svg
[releases-shield]: https://img.shields.io/github/v/release/klausj1/homeassistant-statistics?include_prereleases
[releases]: https://github.com/klausj1/homeassistant-statistics/releases
[hacs-repo-badge]: https://my.home-assistant.io/badges/hacs_repository.svg
[hacs-repo]: https://my.home-assistant.io/redirect/hacs_repository/?owner=klausj1&repository=homeassistant-statistics&category=integration
[config-flow-badge]: https://my.home-assistant.io/badges/config_flow_start.svg
[config-flow]: https://my.home-assistant.io/redirect/config_flow_start?domain=import_statistics
