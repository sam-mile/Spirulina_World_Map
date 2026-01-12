#!/usr/bin/env python3
import csv
import json
import sys
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import cartopy.io.shapereader as shpreader

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from adjustText import adjust_text
from tqdm import tqdm

# Default color schemes
COLOR_SCHEMES = {
    "default": {
        "ocean": "white",
        "land": "#E8E8E8",
        "commercial": "#1E90FF",
        "sites": "black",
        "borders": "white"
    },
    "nature": {
        "ocean": "#E3F2FD",
        "land": "#F5F5DC",
        "commercial": "#2E7D32",
        "sites": "#C62828",
        "borders": "#BDBDBD"
    },
    "vibrant": {
        "ocean": "#E1F5FE",
        "land": "#FFF9C4",
        "commercial": "#FF6F00",
        "sites": "#6A1B9A",
        "borders": "#E0E0E0"
    },
    "grayscale": {
        "ocean": "#FFFFFF",
        "land": "#F0F0F0",
        "commercial": "#757575",
        "sites": "#212121",
        "borders": "#BDBDBD"
    },
    "aqua": {
        "ocean": "#B3E5FC",
        "land": "#FFE0B2",
        "commercial": "#00796B",
        "sites": "#D84315",
        "borders": "#90A4AE"
    }
}

# Country name normalization (Natural Earth vs your CSV)
COUNTRY_ALIASES = {
    "USA": "United States of America",
    "United States": "United States of America",
    "Russia": "Russian Federation",
    "Congo": "Republic of the Congo",
    "DRC": "Democratic Republic of the Congo",
    "Zaire": "Democratic Republic of the Congo",
    "Ivory Coast": "Côte d'Ivoire",
    "Cote d'Ivoire": "Côte d'Ivoire",
}

# Extra fallback queries for tricky site names
EXTRA_SITE_FALLBACKS = {
    "Tomaszowska Reservoir, Poland": [
        "Zalew Tomaszowski, Tomaszow Mazowiecki, Poland",
        "Tomaszowski Reservoir, Tomaszow Mazowiecki, Poland",
        "Zalew Tomaszowski, Poland",
        "Tomaszow Mazowiecki, Poland",
    ]
}


def load_cache(cache_file):
    """Load geocoding cache from JSON file."""
    return json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}


def save_cache(cache, cache_file):
    """Save geocoding cache to JSON file."""
    cache_file.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def parse_fallbacks(s):
    """Parse semicolon-separated fallback queries."""
    if not s:
        return []
    return [x.strip() for x in s.split(";") if x.strip()]


def read_master(csv_path):
    """Read and parse the master CSV file."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    
    rows = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            if not row.get("group") or not row.get("scale") or not row.get("query"):
                continue
            group = row["group"].strip().lower()
            scale = row["scale"].strip().lower()
            query = row["query"].strip()
            label = (row.get("label") or query).strip()
            fallbacks = parse_fallbacks(row.get("fallbacks") or "")

            if scale == "site":
                fallbacks = fallbacks + EXTRA_SITE_FALLBACKS.get(query, [])

            rows.append({
                "group": group,
                "scale": scale,
                "taxon": (row.get("taxon") or "").strip(),
                "query": query,
                "label": label,
                "fallbacks": fallbacks,
            })
    
    if not rows:
        raise ValueError(f"No valid data found in {csv_path}")
    
    return rows


def geocode_one(geocode, cache, cache_file, query, fallbacks):
    """Geocode a single location with fallback options."""
    if query in cache:
        d = cache[query]
        return float(d["lat"]), float(d["lon"]), d.get("used", "CACHE")

    tried = []
    for q in [query] + list(fallbacks):
        tried.append(q)
        try:
            loc = geocode(q)
            if loc is not None:
                lat, lon = float(loc.latitude), float(loc.longitude)
                cache[query] = {"lat": lat, "lon": lon, "used": q}
                save_cache(cache, cache_file)
                return lat, lon, q
        except Exception as e:
            print(f"\n[WARN] Error geocoding '{q}': {e}")

    print("\n[WARN] Geocoding failed:", query)
    print("Tried:")
    for t in tried:
        print("  -", t)
    print("Fix: make query more specific (add town/region/country) or add fallbacks.\n")
    return None, None, None


def normalize_country(name):
    """Normalize country names to match Natural Earth dataset."""
    n = (name or "").strip()
    return COUNTRY_ALIASES.get(n, n)


def export_geocoded_data(commercial_countries, ok_sites, output_file):
    """Export geocoded data to JSON file."""
    data = {
        "commercial_countries": list(commercial_countries),
        "natural_sites": [
            {
                "label": s["label"],
                "query": s["query"],
                "latitude": s["lat"],
                "longitude": s["lon"],
                "taxon": s.get("taxon", ""),
                "geocoded_using": s.get("used", "")
            }
            for s in ok_sites
        ]
    }
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"\nExported geocoded data to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate Spirulina distribution map with commercial and natural habitat data.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Color schemes available: {', '.join(COLOR_SCHEMES.keys())}

Example usage:
  %(prog)s --input data.csv --output my_map.png --color-scheme nature
  %(prog)s -i data.csv -o map.png --export-data geocoded.json
  %(prog)s --list-colors
        """
    )
    
    parser.add_argument('-i', '--input', type=Path, default=Path("spirulina_master.csv"),
                        help='Input CSV file (default: spirulina_master.csv)')
    parser.add_argument('-o', '--output', type=Path, default=Path("spirulina_combined_map"),
                        help='Output file prefix (default: spirulina_combined_map)')
    parser.add_argument('-c', '--cache', type=Path, default=Path("geocode_cache.json"),
                        help='Geocoding cache file (default: geocode_cache.json)')
    parser.add_argument('--color-scheme', choices=list(COLOR_SCHEMES.keys()), default='default',
                        help='Color scheme to use (default: default)')
    parser.add_argument('--list-colors', action='store_true',
                        help='List available color schemes and exit')
    parser.add_argument('--export-data', type=Path,
                        help='Export geocoded data to JSON file')
    parser.add_argument('--dpi', type=int, default=900,
                        help='Output DPI for raster images (default: 900)')
    parser.add_argument('--no-progress', action='store_true',
                        help='Disable progress bars')
    
    args = parser.parse_args()
    
    # List color schemes if requested
    if args.list_colors:
        print("\nAvailable color schemes:")
        print("=" * 60)
        for name, colors in COLOR_SCHEMES.items():
            print(f"\n{name.upper()}:")
            for key, value in colors.items():
                print(f"  {key:12} : {value}")
        return
    
    # Validate input file
    try:
        rows = read_master(args.input)
    except FileNotFoundError as e:
        print(f"\n ERROR: {e}")
        print(f"Please ensure the CSV file exists at: {args.input.resolve()}")
        sys.exit(1)
    except ValueError as e:
        print(f"\n ERROR: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n ERROR reading CSV: {e}")
        sys.exit(1)
    
    # Get color scheme
    colors = COLOR_SCHEMES[args.color_scheme]
    print(f"\nUsing color scheme: {args.color_scheme}")
    
    # Configure matplotlib
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "savefig.dpi": args.dpi,
    })

    # Split rows
    commercial_countries = set()
    noncommercial_sites = []

    for r in rows:
        if r["group"] == "commercial" and r["scale"] == "country":
            commercial_countries.add(normalize_country(r["query"]))
        if r["group"] == "noncommercial" and r["scale"] == "site":
            noncommercial_sites.append(r)

    print(f"\nFound {len(commercial_countries)} commercial countries")
    print(f"Found {len(noncommercial_sites)} natural habitat sites")

    # --- Geocode sites ---
    geolocator = Nominatim(user_agent="spirulina_combined_map")
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)
    cache = load_cache(args.cache)

    ok_sites = []
    
    # Use tqdm for progress bar
    iterator = noncommercial_sites
    if not args.no_progress:
        iterator = tqdm(noncommercial_sites, desc="Geocoding sites", unit="site")
    
    for s in iterator:
        if args.no_progress:
            print(f"Geocoding: {s['query']}")
        lat, lon, used = geocode_one(geocode, cache, args.cache, s["query"], s["fallbacks"])
        if lat is None:
            continue
        s["lat"], s["lon"], s["used"] = lat, lon, used
        ok_sites.append(s)

    print(f"\nSuccessfully geocoded {len(ok_sites)}/{len(noncommercial_sites)} sites")

    # Export data if requested
    if args.export_data:
        export_geocoded_data(commercial_countries, ok_sites, args.export_data)

    # --- Draw map ---
    print("\nGenerating map...")
    fig = plt.figure(figsize=(16, 9), dpi=220)
    proj = ccrs.Robinson()
    ax = plt.axes(projection=proj)
    ax.set_global()
    ax.set_extent([-180, 180, -60, 85], crs=ccrs.PlateCarree())
    ax.axis("off")

    # Base layers with custom colors
    ax.add_feature(cfeature.OCEAN.with_scale("110m"), 
                   facecolor=colors["ocean"], edgecolor="none", zorder=0)
    ax.add_feature(cfeature.LAND.with_scale("110m"), 
                   facecolor=colors["land"], edgecolor=colors["borders"], 
                   linewidth=0.6, zorder=1)
    ax.add_feature(cfeature.BORDERS.with_scale("110m"), 
                   linewidth=0.35, edgecolor=colors["borders"], zorder=2)

    # --- Shade commercial countries ---
    reader = shpreader.Reader(
        shpreader.natural_earth(resolution="110m", category="cultural", name="admin_0_countries")
    )

    shaded_count = 0
    for country in reader.records():
        name_long = country.attributes.get("NAME_LONG") or ""
        name = country.attributes.get("NAME") or ""
        candidates = {name_long, name}

        if any(normalize_country(c) in commercial_countries for c in candidates):
            ax.add_geometries(
                [country.geometry],
                crs=ccrs.PlateCarree(),
                facecolor=colors["commercial"],
                edgecolor=colors["borders"],
                linewidth=0.6,
                zorder=3
            )
            shaded_count += 1

    # --- Plot noncommercial sites as labeled points ---
    plate = ccrs.PlateCarree()
    xs, ys, labs = [], [], []
    for s in ok_sites:
        x, y = proj.transform_point(s["lon"], s["lat"], plate)
        xs.append(x); ys.append(y); labs.append(s["label"])

    if xs:
        ax.scatter(xs, ys, s=46, c=colors["sites"], zorder=6)

        # Initial offsets to help the solver start well
        init = [
            (-1.3e6,  7e5), (1.3e6,  7e5),
            (-1.3e6, -7e5), (1.3e6, -7e5),
            (0.0,  1.2e6), (0.0, -1.2e6),
            (-2.0e6, 0.0), (2.0e6, 0.0),
        ]

        texts = []
        for i, (x, y, lab) in enumerate(zip(xs, ys, labs)):
            dx, dy = init[i % len(init)]
            texts.append(ax.text(
                x + dx, y + dy, lab,
                ha="center", va="center", fontsize=12,
                bbox=dict(boxstyle="square,pad=0.35", facecolor="white",
                          edgecolor="black", linewidth=1.6),
                zorder=7
            ))

        adjust_text(
            texts, x=xs, y=ys, ax=ax,
            expand_text=(1.25, 1.35),
            expand_points=(1.45, 1.60),
            force_text=(0.25, 0.32),
            force_points=(0.42, 0.55),
            lim=5000,
            only_move={"text": "xy"}
        )

        # Leader lines after final label placement
        for x0, y0, t in zip(xs, ys, texts):
            x1, y1 = t.get_position()
            ax.plot([x0, x1], [y0, y1], color="black", linewidth=1.6, zorder=5)

    # Title
    ax.text(
        0.5, 1.02,
        "Spirulina / Arthrospira / Limnospira Distribution Map",
        transform=ax.transAxes,
        ha="center", va="bottom",
        fontsize=16, fontweight="bold"
    )
    
    # Create proper legend with patches and markers
    from matplotlib.patches import Rectangle
    from matplotlib.lines import Line2D
    
    legend_elements = [
        Rectangle((0, 0), 1, 1, facecolor=colors["commercial"], 
                 edgecolor='black', linewidth=1.5, 
                 label='Commercial (country-level)'),
        Line2D([0], [0], marker='o', color='w', 
               markerfacecolor=colors["sites"], markersize=10, 
               markeredgecolor='black', markeredgewidth=1.5,
               label='Non-commercial (site-level)', linestyle='None')
    ]
    
    ax.legend(handles=legend_elements, 
             loc='lower left',
             frameon=True,
             fancybox=False,
             shadow=False,
             framealpha=0.95,
             edgecolor='black',
             fontsize=12,
             bbox_to_anchor=(0.01, 0.02),
             ncol=2)

    # Save outputs
    plt.tight_layout()
    
    output_files = [
        (f"{args.output}.png", "PNG"),
        (f"{args.output}.svg", "SVG"),
        (f"{args.output}.pdf", "PDF")
    ]
    
    for filename, format_name in output_files:
        try:
            fig.savefig(filename, bbox_inches="tight")
            print(f"✓ Saved {format_name}: {filename}")
        except Exception as e:
            print(f"✗ Error saving {format_name}: {e}")

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Commercial countries shaded: {shaded_count}")
    print(f"Natural sites plotted: {len(xs)}")
    print(f"Geocoding cache: {args.cache.resolve()}")
    print(f"Color scheme: {args.color_scheme}")
    print("=" * 60)


if __name__ == "__main__":
    main()