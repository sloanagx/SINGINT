# SINGINT reference catalogs

Run commands from the repository root with the virtual environment active.
Use only datasets you are authorized to process. Keep source files and output
under the ignored `data/production/` directory. The importer does not download
content or determine rights.

## Validate and publish

Use schema-v1 JSON like `data/development/catalog.json` or a UTF-8 CSV with
the exact header below. Each row represents one line. Quote fields containing
commas. Keep IDs stable across updates and consistent with the title and artist.
Rows retain their order within each song. Repeated lines are allowed.

```csv
id,title,artist,line
dev-001,Silver Lanterns,Example Artist,Silver lanterns cross the sky
```

```sh
python -m singint.catalog_tools data/production/input.csv
python -m singint.catalog_tools data/production/input.csv --output data/production/catalog.json
```

Without an output path the command validates only. Publication stages a complete
snapshot on the destination filesystem. Initial publication uses a hard link
and refuses to overwrite an existing file. For a deliberate full replacement,
retain the previous source for rollback and run

```sh
python -m singint.catalog_tools data/production/input.csv --output data/production/catalog.json --replace
```

## Select a catalog

Set this in the local `.env` before starting SINGINT.

```dotenv
SINGINT_CATALOG_PATH=data/production/catalog.json
```

Blank or unset selects the development catalog. Relative paths use the launch
directory. Changing the configured path requires restarting. A missing or
invalid selected file prevents startup. Once running, the bot checks an
explicitly selected file every ten seconds. Invalid updates leave the last
valid catalog active and log a warning. A successful replacement resets
conversation buffers and retains alert cooldowns. To roll back, republish the
previous dataset with `--replace`. Test mode still delivers labeled Discord
alerts. The following checks run entirely offline.

## Benchmark

```sh
python -m singint.catalog_benchmark --catalog data/production/catalog.json
python -m singint.catalog_benchmark --synthetic 10000
```

The benchmark compares ranked search results at a cutoff of 80 with exhaustive
matching. Timing covers search only. The catalog is normalized in memory and
scanned with RapidFuzz on each query. Search cost still grows with catalog size.
The standalone check samples up to ten references, including any deliberately
suppressed phrases, and ten fixed negative examples. Treat this as a smoke test,
not an estimate of server-wide false positives. No reference text is printed.
