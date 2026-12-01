# Withheld and redacted data

This repository is the public working copy of the Hajar Heritage Surveyor. It is
open so the method can be inspected, reused and criticised. It is deliberately
**not** a map of archaeological sites.

## What was removed before publication

| Item | Reason |
|---|---|
| `ops/cycles/**` GeoTIFFs (26 MB) | Georeferenced imagery of survey areas |
| `legacy/` | superseded working dumps, unvetted |
| `training_sites_database.py` | hard-coded site register with names and row-level records |
| `.tif` / `.tiff` / `.gpkg` anywhere in the tree | georeferencing metadata locates sites exactly |
| `web/public/candidates_musandam.json` | candidate catalogue for a named survey block; excluded by policy even at 0.1° |
| `web/public/training_sites.geojson` | calibration site register; excluded by policy even at 0.1° |

## What was degraded rather than removed

- **All coordinate pairs in this repository are snapped to 0.1 degrees** (~11 km).
  This applies to the candidate catalogues in `web/public/`, the dashboards, the
  notebooks, the scripts and the documentation —
  every such value in the tree (verified: a scan for any number of the form
  `NN.NN`–`NN.NNNN` in the Gulf lat/lon range returns zero hits).
- **Site names, labels and notes** in the candidate and training JSON files were
  replaced with `redacted`.
- Region-level and country-level names (Musandam, Hajar, Wadi Al Helo, Dibba) are
  retained: they are already public in the literature and appear in the grant
  application itself.

## Why

Undisclosed archaeological sites in the Gulf are exposed to looting and to
unlicensed detecting. Publishing a precise, machine-readable site map under an
open licence would be, in practice, a looting map. The obfuscation threshold
(0.1 degrees) is the one used in our other project outputs and is reviewed with
the permitting authority.

## Access for reviewers

Exact geometries, the full 114,028-candidate catalogue, the GeoPackage and the
calibration stack are available to grant reviewers and to collaborators under a
data-sharing agreement, on request. Contact the maintainer.
