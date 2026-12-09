# Vlaams-Brabant Offroad GPX (Overpass)

Python-scripts om onverharde wegen, trage wegen, buurtwegen en voetwegen uit OpenStreetMap op te halen via de Overpass API en per gemeente als gecombineerd GPX-bestand op te slaan.

## Bestanden

- `overpass_to_gpx.py`: bevraagt de Overpass API per gemeente en schrijft één `gpx/<Gemeente>_all.gpx` bestand weg.
- `gpx_stats.py`: berekent het aantal segmenten en totale afstand (in km) per gemeente en in totaal.
- `gpx/*_all.gpx`: gecombineerde GPX 1.1-bestanden met alle opgehaalde tracks per gemeente.

## Gebruik

```bash
# Alle 63 gemeenten van Vlaams-Brabant ophalen (bestaande overschrijven)
./overpass_to_gpx.py

# Enkel gemeenten ophalen waarvan *_all.gpx nog niet bestaat
./overpass_to_gpx.py --override=no

# Eén of meer specifieke gemeenten opnieuw ophalen
./overpass_to_gpx.py Grimbergen Vilvoorde

# Statistieken (aantal segmenten en totale afstand in km)
./gpx_stats.py
./gpx_stats.py Grimbergen
```

Geen externe Python-packages vereist (enkel de standaardbibliotheek).

## Licentie & Bronvermelding

- **Scripts (`*.py`)**: beschikbaar onder de [MIT License](LICENSE).
- **GPX-data (`gpx/`)**: kaartgegevens © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), beschikbaar onder de [Open Database License (ODbL 1.0)](https://opendatacommons.org/licenses/odbl/).

> **Opmerking:** De GPX-bestanden zijn automatisch gegenereerd op basis van OpenStreetMap en bevatten ook voetwegen en paden waar fietsen mogelijk niet toegestaan is (bv. `bicycle=no`). Respecteer ter plaatse altijd de lokale verkeersborden, toegangsregels en natuurbeheerregels.

