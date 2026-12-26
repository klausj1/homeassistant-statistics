# ToDos

## Bugs

Unit can be empty: Remove get_unit_from_row. Later on its checked anyhow if the unit matches

## Unsorted backlog

- Ignore empty lines or lines with delimiters only
- Create a performance test for import and export, which measures the total performance, and writes the INFO traces and the duration to somewhere (run pytest -s to see the output)
- Support webserver, so that its not necessary to upload import file and download export file
- Align the keys in the json with yaml (breaking change, or make it compatible)
- skip unknown entities also for export

## Export

- test_export_service.py: Separate to unit-tests and integration-tests
- handle_arguments is used in import, but not in export. Should me made consistent
- custom_components/import_statistics/export_service_helper.py / get_delta_from_stats has "except (ValueError, AttributeError):" twice, without explanation. Hard to understand.
