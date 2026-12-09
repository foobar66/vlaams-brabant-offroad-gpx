#!/usr/bin/env python3
"""Bereken het aantal segmenten en de totale afstand (in km) van GPX-bestanden in gpx/."""

from __future__ import annotations

import argparse
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

GPX_DIR = Path(__file__).resolve().parent / "gpx"


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Afstand in km tussen twee (lat, lon)-coördinaten."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def file_stats(path: Path) -> tuple[float, int]:
    """Geef (totale_km, aantal_segmenten) terug voor één GPX-bestand."""
    km = 0.0
    segs = 0
    for elem in ET.parse(path).iter():
        if elem.tag.endswith("trkseg"):
            pts = [
                (float(p.attrib["lat"]), float(p.attrib["lon"]))
                for p in elem
                if p.tag.endswith("trkpt")
            ]
            km += sum(haversine_km(a, b) for a, b in zip(pts, pts[1:]))
            segs += 1
    return km, segs


def resolve_files(targets: list[str]) -> list[Path]:
    """Bepaal de GPX-bestanden op basis van optionele argumenten (bestandsnaam of gemeentenaam)."""
    if not targets:
        return sorted(GPX_DIR.glob("*_all.gpx"))

    files: list[Path] = []
    existing_by_lower = {p.name.lower(): p for p in GPX_DIR.glob("*.gpx")}

    for target in targets:
        candidate = Path(target)
        if candidate.is_file():
            files.append(candidate)
            continue

        key_all = f"{target.strip().lower()}_all.gpx"
        key_exact = target.strip().lower()
        match = existing_by_lower.get(key_all) or existing_by_lower.get(key_exact)
        if match:
            files.append(match)
        else:
            print(f"Waarschuwing: geen GPX-bestand gevonden voor '{target}'", file=sys.stderr)

    return files


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Bereken het aantal segmenten en totale afstand (km) van GPX-bestanden. "
            "Zonder argumenten worden alle gpx/*_all.gpx bestanden verwerkt."
        )
    )
    parser.add_argument(
        "targets",
        nargs="*",
        help="Optioneel: één of meer gemeentenamen (bv. Grimbergen) of paden naar GPX-bestanden.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    files = resolve_files(args.targets)

    if not files:
        print(f"Geen GPX-bestanden gevonden in {GPX_DIR}.", file=sys.stderr)
        return 1

    rows: list[tuple[float, int, str]] = []
    tot_km = 0.0
    tot_segs = 0

    for path in files:
        km, segs = file_stats(path)
        tot_km += km
        tot_segs += segs
        label = path.name.removesuffix("_all.gpx")
        rows.append((km, segs, label))

    for km, segs, label in sorted(rows, reverse=True):
        avg_m = (km * 1000 / segs) if segs else 0.0
        print(f"{km:7.1f} km  ({segs:4d} segs, gem. {avg_m:4.0f} m)  {label}")

    tot_avg_m = (tot_km * 1000 / tot_segs) if tot_segs else 0.0
    print("-" * 55)
    print(f"{tot_km:7.1f} km  ({tot_segs:4d} segs, gem. {tot_avg_m:4.0f} m)  TOTAAL ({len(rows)} gemeenten)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
