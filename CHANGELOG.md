# Changelog

All notable changes to this project will be documented in this file.

## [5.5.1] - Fix JSON import

### Fixed

- The JSON import did not work because some options like `ignore_unknown_entities` have been configured as mandatory, which cannot be provided to Home Assistant if the action uses JSON format under `data`.

## [5.5.0] - Sub-hourly aggregation and future timestamp opt-in

### Added

- **Sub-hourly import aggregation**: The new `aggregate_to_hours` option combines 15- or 30-minute input rows into full-hour statistic records.
  - Counter `delta` values are summed within each hour.
  - Measurement `mean`, `min`, and `max` values are aggregated into hourly mean, minimum, and maximum values.
  - Cumulative `sum` and `state` rows remain timestamped at full hours.
  - Incomplete hours are imported and reported in `aggregation_warnings`.
  - Duplicate timestamps are rejected.
- **Future timestamp opt-in**: The new `allow_future_timestamps` option can bypass the recent/future timestamp restriction for file and JSON imports. It defaults to `false` and is intended only when explicitly needed. Attention: Importing future timestamp may lead to issues with the Home Assistant database, see e.g. [#154](https://github.com/klausj1/homeassistant-statistics/issues/154), [https://github.com/home-assistant/core/issues/178569](https://github.com/home-assistant/core/issues/178569).

## [5.4.0] - Import usability and sparse counter handling

### Added

- **Import usability improvements**: `import_from_file` and `import_from_json` now accept `counter_mode` and `ignore_unknown_entities` to handle exports with counter columns sum, state and delta (which was previously forbidden) and skip missing recorder entities deliberately.
- **Improved sparse export compatibility**: Files exported with `counter_fields: both` can now be imported without rejecting measurement rows simply because the same file also contains counter data in another representation (via the setting `counter_mode`)
-- **Service response**: Export and import now return the number of exported/imported rows, and in case of `ignore_unknown_entities`=true also the ignored entities
- **Aggregated import validation errors**: Import actions raise an exception containing the first validation error. When multiple errors are found, all errors are written as plain text with source row numbers to `import_errors.log` in the config folder. Failed imports do not write statistics to the database.

### Changes

- -- **Import Service Answer**: The long answer with all the imported statistics and their state `new_data`, `existing_data`, and `no_data` has been removed. Instead, only a summary of the states is returned, with changed keywords: `new_data` -> `entities_with_new_data`, `existing_data` -> `entities_with_existing_data`, `no_data` -> `entities_without_any_data`

### Bug Fixes

- **Counter ambiguity response**: Ambiguous `sum`/`state` + `delta` inputs now stop with clear guidance instead of silently guessing.

## [5.3.0] - Import service response and validation improvements

### Added

- **Optional import service response**: `import_from_file` and `import_from_json` can return per-statistic import results when `response_variable` is set, including `new data`, `existing data`, or `no data` status

### Bug Fixes

- **Sensor column validation**: Import files containing `min`, `max`, or `mean` now provide a clear error message if not all three columns are there (before the service call returned unknown error in this case)

## [5.2.0] - JSON import validation and documentation improvement

### Added

#### JSON import

- **Structured validation for JSON imports**: Malformed JSON payloads are now rejected early with clear error messages and examples of the expected schema
- **Documentation** regarding JSON import has been improved

## [5.1.0] - Mixed-type import, unit-class

### Added

#### Mixed-Type Import

- **Mixed-type import support**: A single CSV/TSV/JSON file can now contain both measurement statistics (min/max/mean) and counter statistics (sum/state)
- **Consistent Unit checks**: If an import file contains different units for the same statistic id, there is an error

Note:

- Delta column remains incompatible with mixed imports — a file with a `delta` column cannot also contain `min`, `max`, `mean`, `sum`, or `state` columns

#### External statistics can be used in the energy dashboard

- When **importing external statistics**, the unit-class (e.g. energy, power, ...) is set automatically depending on the imported unit. This allows to use external statistics with e.g. unit kWh to use them in the energy dashboard.

## [5.0.2]

### Bug Fixes

- **DST handling**: Importing timestamps that fall in a daylight saving time gap (e.g. `29.03.2026 02:00` in `Europe/Berlin`) now returns a clear error message instead of an unhandled exception
- **Future timestamps**: Allow future timestamps (e.g. for weather forecast, ...)

## [5.0.1]

### Changes

- **Empty unit support**: Statistics with empty units (dimensionless quantities) can now be imported
  - Empty cells in the `unit` column are normalized to `None` (NULL in database)
  - Unit validation ensures empty units match database empty units
  - Invalid string literals ("nan", "None", "null") are rejected with clear error messages
  - Error messages display "(empty)" instead of "None" for better clarity
  - Supports CSV, TSV, and JSON import formats

### Bug Fixes

- **Unit check against entity**: The imported unit is now checked against the entity itself as well, not only the statistics. It there is a mismatch in the unit between the entity and entries in statistics_meta already, importing will not work anymore, the issue must be repaired before importing
- **JSON supports Delta**: JSON import now supports delta as well (previously the delta values have been rejected)

## [5.0.0] - Mandatory unit column and unit validation

### ⚠️ BREAKING CHANGES

#### Import statistics now requires unit column

- **Unit column is now mandatory**: All import files (CSV/TSV/JSON) **must** include a `unit` column with the unit of measurement for each statistic.
- **Unit validation**: For existing statistics, the unit in the input file must match the unit already stored in Home Assistant's `statistic_meta` table. Imports with mismatched units will fail with a clear error message.
- **Removed `unit_from_entity` parameter**: The `unit_from_entity` service parameter has been removed. Units are now always read from the input file.

### Changes

#### Import validation improvements

- **Enhanced data integrity**: Unit validation ensures consistency between import files and existing statistics
- **Better error messages**: Error messages regarding wrong values in the imported file (e.g. timestamps, floats) now contain the row (and optional the column) in addition to the wrong value
- **Import Performanc improvement**: Import performance has been improved, but the largest part is still storing the values in the HA database

### Bug Fixes

- **First counter delta is now `0`** instead of empty also in CSV/TSV exports.

---

## [4.3.0] - export_statistics counter field selection & split inventory output files

### Changes

#### Export statistics improvements

- **New optional `counter_fields` parameter** in `export_statistics`.
  - Values:
    - `both` (default): export `state`, `sum`, and `delta`
    - `sum`: export `state` and `sum`
    - `delta`: export `delta` only
  - Scope: currently applies to **CSV/TSV** export only; JSON export remains unchanged.

- **Split inventory output files**: `export_inventory` now writes:
  - a pure table file to the user-provided `.csv`/`.tsv` filename,
  - and a separate summary file with the same base name and `.txt` extension.
  - Summary lines in the `.txt` file no longer use `#` prefixes.

### Bug Fixes

#### Counter delta export

- **First counter delta is now `0`** instead of empty in CSV/TSV exports.
  - This avoids import validation failures when re-importing exported counter data.

---

## [4.2.1] - export_inventory improvements and classification fixes

### Changes

#### Export inventory improvements

- **Refactor classification**: Use the entity registry (including deleted entries) for `Active`/`Orphan`/`Deleted` classification.
- **Simplify orphan handling**: Treat all entities present in the entity registry deleted entries list as `Orphan`.
- **Improve file write error handling**: Inventory file writing now handles permission/OS errors with clearer user-facing messages.
- **Documentation**: Update export inventory category classification documentation.

### Bug Fixes

#### Export inventory improvements

- **Fix orphan classification**: Fixed a bug where entities present in Home Assistant's entity registry `deleted_entities` could be incorrectly classified as `Deleted` when the registry entry had no `orphaned_timestamp`.

---

## [4.2.0] - Orphan detection in export_inventory

### Changes

#### Export inventory improvements

- **Orphan detection**: The inventory now detects orphaned entities — entities that still exist in Home Assistant's `states_meta` table but whose last recorded state is NULL, indicating they are no longer claimed by any integration. These are classified as `Orphan` in the output, making it easy to identify statistics that may need cleanup.
- **Category terminology**: Inventory categories renamed from `Internal` to `Active` for clarity. The four categories are now: `Active`, `Orphan`, `Deleted`, `External`.
- **Summary terminology**: Summary header lines now use `statistics` instead of `statistic_ids` (e.g., `# Total statistics:` instead of `# Total statistic_ids:`)

---

## [4.1.0] - New export_inventory service, automatic separator selection, clearer terminology

### Changes

#### New export inventory service

- Implement new service `import_statistics.export_inventory` that exports metadata-only inventory of all long-term statistics to CSV/TSV file. For more information refer to the section: [Exporting Statistics Inventory](./README.md#exporting-statistics-inventory) in the README.md file

#### Parameter change/improvements

- **Delimiter parameter is now optional**:
  - No longer need to specify delimiter for most users
  - Defaults to comma ',' for .csv files and to tab '\t' for .tsv file
  - Still accepts explicit delimiter if user want specific delimiter
  - **Applies to**:  `import_from_file`, `export_statistics`,  and `export_inventory` services

- **split_by parameter** in `export_statistics` takes new values: the `sensor` value has been replaced by `measurement` but for upward compatibility the `sensor` value is still accepted.

- parameter messages: updated to new terminology (see documentation)

#### File Name Validation

- Supported Input file name is
  - `.csv` or `.tsv` for CSV/TSV import
  - `.json` for JSON import (use `import_from_json` action)
- Supported Output file name is
  - `.json` for JSON export (only for `export_statistics` service)
  - `.csv` or `.tsv` for TSV/CSV export (apply to both `export_statistics` as well as `export_inventory`)
- Any other extension (e.g. .txt) will abort the service with an error message

#### Documentation improvements

- Change in terminology:
  - statistics with `state_class` equal to `measurement` or `measurement_angle` are called **type measurements** instead of **type sensor** as this term was confusing. This change affects several documents.
  - Statistics with `state_class` equal to `total` or `total_increasing` are called **type counter**

- **Improved counter documentation**: Enhanced [`docs/user/counters.md`](docs/user/counters.md) with clearer explanations
- **Enhanced README.md**:
  - Comprehensive export inventory options documentation with detailed parameter descriptions
  - Terminology modification (sensor -> measurement)
  - Fixed several incorrect terminology used
  - File extension validation explained for the different services

---

## [4.0.0] - Wild card based export, export all, developer docu, service parameter improvements

### Breaking Changes

- **Strict Row Validation**: All rows in import files must now be valid, or the entire import fails. Previously, invalid rows were silently skipped during import, which could lead to incomplete data without user awareness. Now, the first invalid row stops the import immediately with a clear error message indicating which row failed and why. This ensures data integrity and provides better feedback to users about data quality issues.

- **Decimal separator parameter format**: Changed from boolean to explicit string selector
  - **Old format**: `decimal: false` (dot) or `decimal: true` (comma)
  - **New format**: `decimal: "dot ('.')"` or `decimal: "comma (',')"`
  - **Migration**: Replace `decimal: false` with `decimal: "dot ('.')"` and `decimal: true` with `"comma (',')"`
  - **Reason**: More explicit and intuitive; eliminates confusion about boolean meaning
  - **Applies to**: Both `import_from_file` and `export_statistics` services

### Changes

#### Export improvements

- **Optional `entities` parameter**: Export all statistics when `entities` is omitted or empty
  - Previously required; now **defaults to exporting all** available statistics
  - entities parameter now accepts **glob patterns using `*` (e.g. `sensor.*_temperature`)**. Useful when exporting a subset of statistic IDs without enumerating them all.
- **Optional `start_time` parameter**: Export from earliest available statistics when omitted
  - Allows exporting complete historical data without knowing the exact start date
- **Optional `end_time` parameter**: Export up to most recent statistics when omitted
  - Allows exporting all data up to present without specifying end date
- **Split statistics option**: New `split_by` parameter to separate sensors and counters into different files
  - When `true`, creates separate files: `filename_sensors.ext` and `filename_counters.ext`
  - Useful for re-importing data since `import_from_file` accepts only one type per file
  - Works with both specific entity lists and "export all" mode
- **Max statistics limit**: New `max_statistics` parameter to limit the number of statistic IDs exported
  - Default: 1000 statistic IDs per export operation
  - Helps manage large datasets and reduce file size/memory usage
  - Statistic IDs are sorted deterministically before applying the limit

#### UI Improvements

- **Enhanced service UI**: The import and export service forms now have improved organization with collapsible sections and better field grouping for easier configuration
- **Decimal delimiter clarity**: The decimal parameter now shows explicit labels like "dot ('.')" and "comma (',')" instead of confusing boolean values, making it clearer which format to use

#### Parameter improvements

- **Timezone parameter now optional, uses HA timezone as default**:
  - Defaults to Home Assistant's configured timezone when omitted
  - No longer need to specify timezone for most users
  - Still accepts explicit timezone identifier for special cases
  - **Applies to**: Both `import_from_file` and `export_statistics` services

- **Delimiter parameter now required with tab as default**:
  - Changed from optional (auto-detect) to required with default `\t` (tab)
  - Auto-detection has been removed as it does not work reliably
  - Eliminates ambiguity and potential parsing errors from auto-detection
  - UI provides dropdown with common delimiters: tab, semicolon, comma, pipe
  - **Applies to**: Both `import_from_file` and `export_statistics` services

#### File Encoding Validation

- **UTF-8 encoding validation for import files**: Automatically detects and reports encoding issues before processing
  - Prevents import failures due to encoding problems with special characters in units

#### Developer habitability

- **Added VSCode tasks** for easier development (see [`docs/dev/vscode_tasks.md`](docs/dev/vscode_tasks.md))
  - Tasks for linting, testing, and running Home Assistant

#### Documentation improvements

- **New troubleshooting guide**: Added comprehensive [`docs/user/troubleshooting-tips.md`](docs/user/troubleshooting-tips.md) covering:
  - Installation issues
  - File format problems (column names, delimiters, encoding)
  - Timestamp format requirements
  - Common error messages and solutions
- **Enhanced developer documentation**: Improved [`docs/dev/README.md`](docs/dev/README.md) with detailed setup and testing instructions
- **Improved counter documentation**: Enhanced [`docs/user/counters.md`](docs/user/counters.md) with clearer explanations
- **Developer workflow documentation**: Added comprehensive guides for contributors:
  - [`docs/dev/vscode_debugging.md`](docs/dev/vscode_debugging.md) - VSCode debugging setup and configuration
  - [`docs/dev/vscode_tasks.md`](docs/dev/vscode_tasks.md) - VSCode tasks for common development workflows
  - [`docs/dev/pr_process.md`](docs/dev/pr_process.md) - Pull request process and guidelines
- **Architecture documentation**: Moved and improved architecture documentation to [`docs/dev/architecture.md`](docs/dev/architecture.md)
- **Enhanced README.md**: Significantly improved user documentation with:
  - Better table formatting for all sections
  - Comprehensive export options documentation with detailed parameter descriptions
  - Multiple YAML examples for common export scenarios (selected entities, all statistics, split files, max statistics limit)
  - Clearer structure and improved readability throughout
- **Debug logging guide**: Added comprehensive documentation on how to enable and use debug logging for troubleshooting ([`docs/user/debug-logging.md`](docs/user/debug-logging.md))

### Bug Fixes

- **Better error messages**: Export now provides clearer error messages when no data is found for the specified entities or time range, or when there is no data in the database at all ([#167](https://github.com/klausj1/homeassistant-statistics/issues/167))
- **Improved column validation error messages**: More descriptive errors when unknown columns are detected
  - Now lists all invalid columns found in the file
  - Helps users quickly identify delimiter problems, typos, incorrect column names

## [3.0.1] - Bug Fixes For Delta Import/Export Feature

### Fixed

#### Timestamp Sorting and Processing

- **Fixed timestamp sorting in CSV/TSV exports**: Export now sorts by numeric timestamps instead of formatted strings
  - Before the values in the delta column have been wrong because of the wrong sorting
- **Fixed timestamp range detection for imports**:
  - Previously used string min/max which gave alphabetical order instead of chronological
  - Affects both delta and non-delta imports when validating timestamp ranges
  - Could cause incorrect reference selection for delta conversion or incorrect future timestamp validation
  - Now ensures correct chronological order when determining import time ranges

## [3.0.0] - Delta Import Feature

### Added

#### Delta Import Support

- **Delta column import**: Import counter statistics using delta (change) values instead of absolute sum/state values
  - Automatically detects when a `delta` column is present in the import file
  - Converts delta values to absolute sum/state values using existing database values as reference points
  - Supports three scenarios:
    1. Import before oldest database value (backward calculation)
    2. Import after newest database value (forward accumulation)
    3. Import in the middle of existing range (overwrites with new deltas)

#### Validation

- Timestamp validation to prevent future values

### Changed

#### Import Behavior

- **Import is now synchronous**: The import action waits until all data is committed to the database before returning
  - Provides immediate feedback on import completion
  - Eliminates race conditions when chaining imports

#### Export Enhancement

- Export now includes calculated `delta` column for counter statistics
- Delta column shows the change between consecutive hours
- Exported files can be directly used for delta imports (after removing sum/state columns)

### Migration Notes

This is a backward-compatible change. Existing imports using sum/state columns continue to work as before. The new delta import functionality is automatically activated when a `delta` column is detected in the import file.

No action required for existing users. New delta import feature is opt-in by using the delta column.
