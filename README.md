# Spirulina Distribution Map Generator

A small command-line tool to generate a **world map** that combines:

- **Commercial production / market countries** (shaded by country)
- **Natural habitat sites** (plotted as points with labels)

The script reads a simple CSV file, geocodes the site locations using **OpenStreetMap (Nominatim)**, and saves the map as **PNG, SVG, and PDF**.

## Outputs

When you run the script, it writes:

- `<output_prefix>.png`
- `<output_prefix>.svg`
- `<output_prefix>.pdf`

Optional:
- `--export-data geocoded.json` exports the successfully geocoded site metadata as JSON.
- A geocoding cache (default: `geocode_cache.json`) to avoid re-querying Nominatim.

## Input CSV format

Required columns:

| column | required | example | meaning |
|---|---:|---|---|
| `group` | ✅ | `commercial` / `noncommercial` | dataset group |
| `scale` | ✅ | `country` / `site` | how to interpret `query` |
| `query` | ✅ | `Sri Lanka` / `Lake Bogoria, Kenya` | value to geocode / match |
| `label` | ✅ (recommended) | `Kenya (Lake Bogoria)` | label shown on the map |
| `fallbacks` | optional | `Kenya; Lake Bogoria` | semicolon-separated alternate queries |
| `taxon` | optional | `Arthrospira/“Spirulina”` | stored in exported JSON |

A small example dataset is included at: `data/spirulina_master.csv`.

## Installation

### Recommended (conda)

`cartopy` is easiest to install from **conda-forge**.

```bash
conda env create -f environment.yml
conda activate spirulina-map
```

### pip (may require system deps)

```bash
python -m venv .venv
source .venv/bin/activate  # (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
```

> Note: pip installs for `cartopy` can be tricky on some systems. If pip fails, use the conda method above.

## Usage

Basic:

```bash
python spirulina_map.py -i data/spirulina_master.csv -o spirulina_combined_map
```

Export geocoded sites:

```bash
python spirulina_map.py -i data/spirulina_master.csv -o spirulina_combined_map --export-data geocoded_sites.json
```

List available color schemes:

```bash
python spirulina_map.py --list-colors
```

Use a specific scheme:

```bash
python spirulina_map.py -i data/spirulina_master.csv -o spirulina_combined_map --color-scheme nature
```

(Replace `nature` with one of the names shown by `--list-colors`.)

## Notes on geocoding (Nominatim)

- The script uses **Nominatim** via `geopy`, with rate limiting.
- Keep and re-use `geocode_cache.json` to avoid repeated requests.
- If you are geocoding many sites, consider preparing coordinates offline or batching responsibly.

## Repository layout

```
.
├── spirulina_map.py
├── data/
│   └── spirulina_master.csv
├── examples/
│   └── minimal_input.csv
├── requirements.txt
├── environment.yml
└── LICENSE
```

## License

MIT (see `LICENSE`).
