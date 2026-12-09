#!/usr/bin/env python3
"""Haal onverharde wegen op via de Overpass API en maak per gemeente één gecombineerd GPX-bestand aan."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

GPX_NS = "http://www.topografix.com/GPX/1/1"
ET.register_namespace("", GPX_NS)

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

GEMEENTEN = [
    "Aarschot",
    "Affligem",
    "Asse",
    "Beersel",
    "Begijnendijk",
    "Bekkevoort",
    "Bertem",
    "Bever",
    "Bierbeek",
    "Boortmeerbeek",
    "Boutersem",
    "Diest",
    "Dilbeek",
    "Drogenbos",
    "Geetbets",
    "Glabbeek",
    "Grimbergen",
    "Haacht",
    "Halle",
    "Herent",
    "Hoegaarden",
    "Hoeilaart",
    "Holsbeek",
    "Huldenberg",
    "Kampenhout",
    "Kapelle-op-den-Bos",
    "Keerbergen",
    "Kortenaken",
    "Kortenberg",
    "Kraainem",
    "Landen",
    "Lennik",
    "Leuven",
    "Liedekerke",
    "Linkebeek",
    "Linter",
    "Londerzeel",
    "Lubbeek",
    "Machelen",
    "Meise",
    "Merchtem",
    "Opwijk",
    "Oud-Heverlee",
    "Overijse",
    "Pajottegem",
    "Pepingen",
    "Roosdaal",
    "Rotselaar",
    "Scherpenheuvel-Zichem",
    "Sint-Genesius-Rode - Rhode-Saint-Genèse",
    "Sint-Pieters-Leeuw",
    "Steenokkerzeel",
    "Ternat",
    "Tervuren",
    "Tielt-Winge",
    "Tienen",
    "Tremelo",
    "Vilvoorde",
    "Wemmel",
    "Wezembeek-Oppem",
    "Zaventem",
    "Zemst",
    "Zoutleeuw",
]

OUTPUT_DIR = Path(__file__).resolve().parent / "gpx"

UNPAVED_SURFACE_RE = (
    "(^|;)(unpaved|gravel|fine_gravel|compacted|dirt|earth|ground|mud|sand|"
    "grass|grass_paver|pebblestone|woodchips|wood|shells|grit|clay|rock|stone|"
    "cobblestone|unhewn_cobblestone)(;|$)"
)
PAVED_SURFACE_RE = (
    "^(asphalt|paved|concrete|concrete:lanes|concrete:plates|paving_stones|sett)$"
)

QUERY_TEMPLATE = """[out:json][timeout:120];

area["name"="{gemeente}"]["admin_level"="8"]->.areas;

(
  // 1. Track, path, bridleway: met onverharde surface OF tracktype grade2..5 OF mtb:scale
  way["highway"~"^(track|path|bridleway)$"]
     ["surface"~"{unpaved_surface}"]
     (area.areas);

  way["highway"~"^(track|path|bridleway)$"]
     ["tracktype"~"^(grade2|grade3|grade4|grade5)$"]
     ["surface"!~"{paved_surface}"]
     (area.areas);

  way["highway"~"^(track|path|bridleway)$"]
     ["mtb:scale"]
     (area.areas);

  // 2. Track, path, bridleway zonder surface- en tracktype-tag (ongetagde offroad-stroken)
  way["highway"~"^(track|path|bridleway)$"]
     ["surface"!~"."]
     ["tracktype"!~"."]
     (area.areas);

  // 3. Footway, cycleway, unclassified, service, residential, road, pedestrian met expliciet onverharde surface
  way["highway"~"^(footway|cycleway|unclassified|service|residential|road|pedestrian)$"]
     ["surface"~"{unpaved_surface}"]
     (area.areas);

  // 4. Service, unclassified of road met tracktype grade2..5 (zonder verharde surface)
  way["highway"~"^(service|unclassified|road)$"]
     ["tracktype"~"^(grade2|grade3|grade4|grade5)$"]
     ["surface"!~"{paved_surface}"]
     (area.areas);

  // 5. Footway, cycleway, service of unclassified met mtb:scale of slechte smoothness (zonder verharde surface)
  way["highway"~"^(footway|cycleway|service|unclassified)$"]
     ["mtb:scale"]
     ["surface"!~"{paved_surface}"]
     (area.areas);

  way["highway"~"^(footway|cycleway|service|unclassified)$"]
     ["smoothness"~"^(bad|very_bad|horrible|very_horrible|impassable)$"]
     ["surface"!~"{paved_surface}"]
     (area.areas);

  // 6. Ongetagde footways (geen trottoir/oversteekplaats) waar fietsen toegestaan is of die een naam/trage-weg-tag hebben
  way["highway"="footway"]
     ["surface"!~"."]
     ["footway"!~"^(sidewalk|crossing|traffic_island|link)$"]
     ["bicycle"~"^(yes|designated|permissive)$"]
     (area.areas);

  way["highway"="footway"]
     ["surface"!~"."]
     ["footway"!~"^(sidewalk|crossing|traffic_island|link)$"]
     ["name"]
     (area.areas);
)->.candidates;

(
  way.candidates["access"~"^(private|no)$"]["bicycle"!~"^(yes|designated|permissive)$"]["foot"!~"^(yes|designated|permissive)$"];
)->.excluded;

(
  (.candidates; - .excluded;);
  // 7. Alle Buurtwegen en Voetwegen (ongeacht surface)
  way["highway"]["name"~"buurtweg|voetweg", i](area.areas);
);

out body;
>;
out skel qt;
"""


def fetch_overpass(query: str, max_retries: int = 6) -> dict:
    """Voer een Overpass-query uit en geef het geparseerde JSON-resultaat terug."""
    encoded = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        endpoint = OVERPASS_ENDPOINTS[(attempt - 1) % len(OVERPASS_ENDPOINTS)]
        request = urllib.request.Request(
            endpoint,
            data=encoded,
            headers={
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
                "Accept": "application/json",
                "User-Agent": "overpass-to-gpx/1.0 (Python)",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=150) as response:
                body = response.read().decode("utf-8", errors="replace").strip()
                if not body:
                    raise ValueError("Leeg antwoord ontvangen van server")
                data = json.loads(body)
                if not isinstance(data, dict) or "elements" not in data:
                    raise ValueError(f"Onverwacht antwoord: {body[:200]}")
                return data
        except (
            urllib.error.HTTPError,
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            ValueError,
        ) as exc:
            last_error = exc
            wait_seconds = 5 * attempt
            print(
                f"  Waarschuwing: poging {attempt}/{max_retries} via {endpoint} mislukt ({exc}). "
                f"Opnieuw proberen over {wait_seconds}s...",
                flush=True,
            )
            time.sleep(wait_seconds)

    raise RuntimeError(f"Overpass API niet bereikbaar na {max_retries} pogingen: {last_error}")


def build_trk_element(
    way: dict,
    nodes: dict[int, tuple[float, float]],
    gemeente: str,
) -> ET.Element | None:
    """Bouw een GPX <trk>-element voor een OSM way. Geeft None terug bij < 2 punten."""
    way_id = way["id"]
    tags = way.get("tags", {})
    coords = [nodes[nid] for nid in way.get("nodes", []) if nid in nodes]

    if len(coords) < 2:
        return None

    trk = ET.Element("trk")
    name = tags.get("name") or f"Way {way_id}"
    ET.SubElement(trk, "name").text = name

    desc_parts = [f"gemeente={gemeente}", f"osm_way_id={way_id}"]
    for key in ("highway", "surface", "tracktype", "smoothness", "mtb:scale", "bicycle", "foot", "access"):
        if key in tags:
            desc_parts.append(f"{key}={tags[key]}")
    ET.SubElement(trk, "desc").text = ", ".join(desc_parts)

    trkseg = ET.SubElement(trk, "trkseg")
    for lat, lon in coords:
        ET.SubElement(trkseg, "trkpt", {"lat": f"{lat:.7f}", "lon": f"{lon:.7f}"})

    return trk


def write_gpx_document(tracks: list[ET.Element], output_path: Path) -> None:
    """Schrijf één of meerdere <trk>-elementen als geldig GPX 1.1-bestand weg met OSM-attributie."""
    gpx = ET.Element(
        "gpx",
        {
            "version": "1.1",
            "creator": "overpass_to_gpx.py",
            "xmlns": GPX_NS,
        },
    )

    metadata = ET.SubElement(gpx, "metadata")
    copyright_el = ET.SubElement(metadata, "copyright", {"author": "OpenStreetMap contributors"})
    ET.SubElement(copyright_el, "license").text = "https://opendatacommons.org/licenses/odbl/"
    link_el = ET.SubElement(metadata, "link", {"href": "https://www.openstreetmap.org/copyright"})
    ET.SubElement(link_el, "text").text = "© OpenStreetMap contributors (ODbL 1.0)"

    for trk in tracks:
        gpx.append(trk)

    tree = ET.ElementTree(gpx)
    ET.indent(tree, space="  ")
    tree.write(output_path, encoding="utf-8", xml_declaration=True)


def safe_filename_prefix(gemeente: str) -> str:
    """Maak een propere bestandsnaam-prefix (bv. 'Sint-Genesius-Rode' i.p.v. tweetalige OSM-naam)."""
    return gemeente.split(" - ")[0].strip().replace("/", "_")


def resolve_gemeenten(requested: list[str]) -> list[str]:
    """Bepaal de lijst van gemeenten op basis van CLI-argumenten (case-insensitive match op standaardlijst)."""
    if not requested:
        return list(GEMEENTEN)

    known_by_lower: dict[str, str] = {}
    for g in GEMEENTEN:
        known_by_lower[g.lower()] = g
        known_by_lower[safe_filename_prefix(g).lower()] = g

    result: list[str] = []
    for name in requested:
        canonical = known_by_lower.get(name.strip().lower(), name.strip())
        if canonical and canonical not in result:
            result.append(canonical)
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Haal onverharde wegen op via de Overpass API en maak per gemeente één gecombineerd "
            "<Gemeente>_all.gpx bestand aan. Zonder argumenten worden alle standaardgemeenten verwerkt."
        )
    )
    parser.add_argument(
        "gemeenten",
        nargs="*",
        help=(
            "Optioneel: één of meer gemeentenamen (bv. Grimbergen). "
            "Zonder argumenten worden alle 63 gemeenten van Vlaams-Brabant verwerkt."
        ),
    )
    parser.add_argument(
        "--override",
        type=str.lower,
        choices=("yes", "no"),
        default="yes",
        help=(
            "Overschrijf bestaande <Gemeente>_all.gpx bestanden ('yes', standaard) of sla gemeenten "
            "waarvan het bestand al bestaat over zonder Overpass te bevragen ('no')."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    gemeenten = resolve_gemeenten(args.gemeenten)
    override = args.override == "yes"

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    processed_ways: set[int] = set()
    total_tracks = 0
    total_skipped = 0
    total_skipped_gemeenten = 0

    for idx, gemeente in enumerate(gemeenten, start=1):
        file_prefix = safe_filename_prefix(gemeente)
        combined_file = OUTPUT_DIR / f"{file_prefix}_all.gpx"

        if not override and combined_file.exists():
            print(
                f"\n[{idx}/{len(gemeenten)}] Gemeente: {gemeente} - "
                f"gpx/{file_prefix}_all.gpx bestaat al (--override=no), overgeslagen.",
                flush=True,
            )
            total_skipped_gemeenten += 1
            continue

        print(f"\n[{idx}/{len(gemeenten)}] Gemeente: {gemeente} - Overpass data ophalen...", flush=True)
        query = QUERY_TEMPLATE.format(
            gemeente=gemeente,
            unpaved_surface=UNPAVED_SURFACE_RE,
            paved_surface=PAVED_SURFACE_RE,
        )

        try:
            data = fetch_overpass(query)
        except RuntimeError as exc:
            print(f"  FOUT bij {gemeente}: {exc}", file=sys.stderr, flush=True)
            continue

        elements = data.get("elements", [])
        nodes: dict[int, tuple[float, float]] = {
            el["id"]: (el["lat"], el["lon"])
            for el in elements
            if el.get("type") == "node" and "lat" in el and "lon" in el
        }
        ways = [el for el in elements if el.get("type") == "way"]

        print(f"  Gemeente {gemeente}: {len(ways)} ways gevonden.", flush=True)

        gemeente_tracks: list[ET.Element] = []
        for way_idx, way in enumerate(ways, start=1):
            way_id = way["id"]
            if way_id in processed_ways:
                print(
                    f"  [{gemeente}] ({way_idx}/{len(ways)}) Way {way_id} al eerder toegevoegd in deze run, overgeslagen.",
                    flush=True,
                )
                total_skipped += 1
                continue

            way_name = way.get("tags", {}).get("name")
            name_suffix = f" ({way_name})" if way_name else ""
            trk = build_trk_element(way, nodes, gemeente)

            if trk is not None:
                print(
                    f"  [{gemeente}] ({way_idx}/{len(ways)}) Track toevoegen voor way {way_id}{name_suffix}",
                    flush=True,
                )
                processed_ways.add(way_id)
                gemeente_tracks.append(trk)
                total_tracks += 1
            else:
                print(
                    f"  [{gemeente}] ({way_idx}/{len(ways)}) Way {way_id} heeft minder dan 2 geldige punten, overgeslagen.",
                    flush=True,
                )
                total_skipped += 1

        write_gpx_document(gemeente_tracks, combined_file)
        print(
            f"  [{gemeente}] Opgeslagen ({len(gemeente_tracks)} tracks) -> gpx/{file_prefix}_all.gpx",
            flush=True,
        )

        # Korte pauze tussen gemeenten om de Overpass API niet te overbelasten
        if idx < len(gemeenten):
            time.sleep(2)

    print(
        f"\nKlaar! {total_tracks} tracks opgeslagen in *_all.gpx bestanden in {OUTPUT_DIR} "
        f"({total_skipped} ways overgeslagen, {total_skipped_gemeenten} gemeenten overgeslagen).",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
