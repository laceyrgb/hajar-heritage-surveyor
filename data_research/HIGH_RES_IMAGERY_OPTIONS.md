# High-Resolution Imagery Options for Hajar Heritage Surveyor

> **Project context.** Open-source archaeological detection across ~2,100 km² of the UAE Al Hajar Mountains. Targets: settlements, agricultural terraces, falaj channels, cairns, watchtowers. Existing baseline: free Esri / Esri Clarity / Google / Bing / Yandex / Esri Wayback tiles (z13–19) + Sentinel-2 multispectral via GEE. Need: better than ~0.3–0.6 m globally, ideally a path to 0.1–0.3 m, and licenses compatible with open-source derivatives.
>
> **Critical constraint.** The project is run from the UAE by an independent developer (not an accredited university or US-federal-funded researcher). Many "free for research" programs gate on institutional or geographic affiliation. The constraints below are filtered with that in mind.

---

## Executive Summary — Top 3 Actionable Next Steps

1. **Sign up for an Airbus OneAtlas 1-month free trial (€500 credit) and burn it on Pléiades Neo 30 cm strips over high-priority Hajar polygons.** No university affiliation required, no negotiation, pay-as-you-go after trial. At Pléiades-Neo archive pricing (~€7/km² for 30 cm), €500 buys ~70 km² of native 30 cm — enough to cover a hand-picked dozen of the highest-value sub-AOIs (Wadi Al Helo, Bidaa Bint Saud, Hili, Jebel Hafit fringe, Mleiha, Maleha, Wadi Suq) at a resolution 2–6× sharper than anything currently in the tile archive. URL: <https://oneatlas.airbus.com/free-trial>.
2. **Add MapTiler Satellite as a 4th tile source in `01_imagery_acquisition.py` (free tier, no card, global 1–2 m/px with 8 cm/px locally).** Drop-in XYZ URL; just another provider behind the same fetcher. This is the single highest-leverage zero-cost upgrade and gives a second opinion vs. Esri/Google in the dense-pixel zoom range. Plug it in this week.
3. **Wire up the `allenai/satlas-super-resolution` ESRGAN model as an offline 4× upsampler on Sentinel-2 RGB chips, gated on chips that show candidate detections in the inference pipeline.** This converts 10 m S2 → ~2.5 m super-resolved imagery for follow-up review at zero recurring cost and zero geopolitical restrictions. Caveat: model was trained on US (NAIP) pairs, so use it as a visualisation aid + ML input feature, **not** as ground truth for detection.

Everything below ranks the rest of the option space and is intended to be a one-stop decision document. Cost estimates assume the full 2,100 km² Hajar AOI unless noted.

---

## 1 — Free / Educational Programs

### 1.1 Planet Labs Education and Research Program — *limited, not a fit at Basic tier*

- **Resolution:** PlanetScope 3 m daily; SkySat 50 cm (Campus tier only).
- **Cost / quota:**
  - **Basic — free.** 3,000 km²/month of PlanetScope + RapidEye + 30-day-delayed global mosaics. PlanetScope archive only.
  - **Research — US$15,000/yr.** 30 M km²/yr PlanetScope.
  - **Campus — US$35,000/yr.** 100 M km²/yr PlanetScope **+ archived SkySat (50 cm)**.
- **Eligibility:** Students, researchers, faculty, technical staff at accredited universities. **NGO/government employees are NOT eligible.** University email address required. Approval takes up to 3 weeks; Planet may request documentation. Solo independent researcher with no university affiliation = **not eligible**.
- **Access:** Planet Explorer + Planet API (CLI, Python `planet` SDK), Sentinel Hub integration, QGIS plugin, GEE for NICFI only.
- **License:** Non-commercial; derived products MAY be published in peer-reviewed manuscripts with attribution; **derivatives may NOT be sold or used in commercial value-added products.** Whether open-source publication on GitHub of derived training labels / detection rasters qualifies as "non-commercial publication" is grey — Planet's standard guidance is to ask `science@planet.com` if you intend to redistribute pixels.
- **UAE coverage:** Yes, full PlanetScope global coverage daily.
- **Integration difficulty:** Medium — STAC catalog, GeoTIFF download, AOI clipping; the Python SDK is mature.
- **Verdict for this project:** **Skip unless you can attach to an accredited university** (e.g. Khalifa University, NYU Abu Dhabi, UAEU). If you do attach, Basic tier alone is enough for an entire 2,100 km² monthly mosaic at 3 m, but **SkySat 50 cm is only in the $35K Campus tier and is the imagery you actually want**. PlanetScope at 3 m is not meaningfully better than the existing Sentinel-2 (10 m) + Esri (~0.6 m) stack.
- **Application:** <https://www.planet.com/industries/education-and-research/> → "Apply". FAQ on SkySat inclusion: <https://support.planet.com/hc/en-us/articles/360016382257>.

### 1.2 Maxar / Vantor Open Data Program — *free, disaster-only, no UAE archaeology imagery*

- **Resolution:** 30–50 cm native.
- **Cost:** Free. Public domain via CC BY-NC 4.0 (note: **non-commercial** clause).
- **Eligibility:** Anyone.
- **Access:** STAC catalog at `https://maxar-opendata.s3.amazonaws.com/events/catalog.json`. AWS Registry of Open Data. QGIS plugin "Maxar Open Data". Python via `pystac-client` and `rasterio`. Repo of catalogs in CSV/GeoJSON/MosaicJSON: <https://github.com/opengeos/maxar-open-data>.
- **License:** CC BY-NC 4.0 — incompatible with using derivatives in any commercial offering, but OK for open-source academic-style publication with attribution.
- **UAE coverage:** **None as of program inception.** All releases are activated for specific disaster events (LA Palisades / Eaton fires Jan 2025; Ostrava floods Sep 2024; etc.). UAE / Oman Hajar Mountains have never been an activation. The 30 cm imagery is captured at event time, then released; without a disaster in the AOI it will not appear.
- **Verdict:** **Not usable for this project.** Keep on a watchlist — register interest via `opendata@vantor.com` so the next regional activation (e.g. a future Gulf flood) auto-notifies.

### 1.3 NASA CSDA (Commercial Smallsat Data Acquisition) — *not eligible*

- **Resolution:** Maxar 30 cm; Planet 3 m; Airbus Pléiades 50 cm; BlackSky 1 m; Capella SAR 50 cm; ICEYE SAR 1 m; etc.
- **Cost:** Free for authorised users.
- **Eligibility:** **NASA-funded investigators, US Federal civilian agencies, and US National Science Foundation funded researchers.** Planet data subset is even narrower (US Federal civilian + NSF only). UAE-based independent researcher: **not eligible.**
- **Access:** <https://csdap.earthdata.nasa.gov/> with NASA Earthdata Login + authorization request form.
- **Verdict:** **Skip.** Would only become available via a US co-author with active NASA grant.

### 1.4 ESA Third Party Missions (TPM) — *blocked by residency requirement for the primary "free archive" path*

- **Resolution:** Pléiades 50 cm pan / 2 m MS; Pléiades Neo 30 cm pan / 1.2 m MS; WorldView-1/2/3/4/Legion 30–50 cm; SPOT 1.5 m; Vision-1 87 cm; Geosat-2 75 cm; KOMPSAT 50 cm.
- **Cost:** Free at quota for approved projects.
- **Eligibility:**
  - **Pléiades ESA archive ("fast registration"):** "Residents of ESA Member States and ESA Cooperating/Associate States and Canada." UAE is neither. **Blocked.**
  - **Pléiades / WorldView "full archive and tasking" (Project Proposal route):** Wider eligibility — civil Earth-observation research, non-commercial / non-operational, evaluated case-by-case. Non-EU researchers HAVE been approved historically when the science is strong and there is a European collaborator.
- **Access:** EO Sign In at <https://earth.esa.int/> → submit Project Proposal via the User Services Portal (`esatellus.service-now.com`). Typical evaluation 2 weeks – 2 months.
- **License:** Research / non-commercial; **derivatives must be acknowledged and the pixels themselves cannot be redistributed.** Detection masks / annotations derived from pixels are usually fine to open-source; the raw TIFFs are not.
- **UAE coverage:** Full global archives.
- **Verdict:** **Pursue via Project Proposal with a European or ESA-cooperating co-PI** (e.g. someone at IRSA, CNRS, UCL Qatar, DLR). Alone, the application is unlikely to be approved. If you can get the co-PI, this is **the best free path to 30–50 cm imagery over the full 2,100 km² AOI** and worth the calendar months.
- **Application:** <https://earth.esa.int/eogateway/missions/third-party-missions> → "Project Proposal" workflow. Data access guide PDF: <https://earth.esa.int/eogateway/documents/20142/37627/Third-Party-Mission-Data-Access-Guide.pdf>.

### 1.5 Copernicus Contributing Missions / VHR_IMAGE_2024 — *Europe-only coverage*

- **Resolution:** 30 cm – 1 m (Pléiades, Pléiades Neo, Geosat-2, Vision-1 mosaic).
- **Cost:** Free.
- **Eligibility:** EU-funded research projects, public authorities, and now also non-space research projects under EU funding.
- **UAE coverage:** **No.** VHR_IMAGE_2024 is "cloud-free coverage of Europe". CCM tasking outside Europe is theoretically possible via Copernicus user requests but only for Copernicus services (climate, security, emergency) — archaeology is not in scope.
- **Verdict:** **Skip for AOI.** Could be useful as a methodological reference (download a sample Pléiades scene over a European archaeological site to develop / tune the ESRGAN super-resolution + detector pipeline against known 30 cm ground truth).
- **Portal:** <https://dataspace.copernicus.eu/>.

### 1.6 Sentinel Hub Sponsored Research — *the one that might work*

- **Resolution:** Pléiades 50 cm, PlanetScope 3 m, WorldView 30 cm, etc., via Sentinel Hub's processing layer.
- **Cost:** Free at quota for "ESA-sponsored" / "precommercial exploitation" projects.
- **Eligibility:** Open application — for "research or precommercial exploitation", no strict residency requirement listed. Approval is per-project.
- **Quota:** Modest; Pléiades quota is sold at €100 / 11 km² baseline, sponsored projects get a multiple of this. Confirmed sponsored quotas in the literature run 100–1,000 km² typical.
- **Access:** Sentinel Hub OGC + Process API. Tile URL / WMTS endpoint directly consumable by `01_imagery_acquisition.py`.
- **License:** Non-commercial; derived analytics permitted.
- **Verdict:** **Apply.** This is probably the single most accessible "free VHR for an independent UAE researcher" route. Email `info@sentinel-hub.com` referencing the project + GitHub repo and ask for an ESA-sponsored research account. Expected outcome: small Pléiades quota (50–200 km²) + free Sentinel-2 processing.
- **Form:** <https://www.sentinel-hub.com/explore/research/> (research application). FAQ on commercial data: <https://www.sentinel-hub.com/faq/how-can-i-get-access-commercial-data-planet-rapideye-pleiades-etc/>.

### 1.7 Airbus OneAtlas Free Trial — *easy, no affiliation required*

- **Resolution:** Pléiades Neo 30 cm, Pléiades 50 cm, SPOT 1.5 m.
- **Cost:** **€500 in usable credit, 1 month free trial.** Pay-as-you-go after.
- **Eligibility:** Anyone with email + name. No university check.
- **Access:** Living Library subscription via <https://oneatlas.airbus.com/free-trial>. Streaming or full download. WMTS endpoint usable in QGIS / your pipeline.
- **License:** Trial license is for evaluation; commercial / research follow-up requires paid order. Derivatives from trial pixels are technically tied to the trial license — pragmatically, derived detection masks for open-source GitHub publication are usually fine if pixels aren't republished.
- **UAE coverage:** Yes.
- **Integration:** Easy. WMTS / GeoTIFF / streaming all supported.
- **Verdict:** **DO THIS FIRST.** Burns down to a small selected polygon set — the right move is to pre-pick ~10 priority sub-AOIs (covering ~50–80 km² of the 2,100) where 30 cm Pléiades Neo would materially change the science, then spend the credit there.
- **Pricing reference (post-trial):** Archive Pléiades-Neo 30 cm ≈ €18 / km² with 25 km² minimum order; Archive Pléiades 50 cm ≈ €3.80 / km² with no minimum. 2,100 km² @ Pléiades 50 cm archive ≈ €8,000; @ Pléiades-Neo 30 cm archive ≈ €38,000.

### 1.8 ICEYE SAR Open Data — *worth integrating as a complementary band*

- **Resolution:** 1 m SAR (StripMap), 50 cm SAR (Spot) — but open data is mostly 1 m StripMap.
- **Cost:** Free, no registration, no AWS credentials.
- **Access:** Public S3 bucket; STAC catalog at <https://registry.opendata.aws/iceye-opendata/>.
- **License:** CC BY 4.0 — **open-source compatible.**
- **UAE coverage:** Spotty — driven by disaster activations and demo collections. Check <https://www.iceye.com/open-data-initiative> for current scenes over the Gulf.
- **Why it matters:** SAR penetrates surface dust, sees subsurface features in dry / bare conditions — Khalifa University's Saruq Al-Hadid work is exactly this. Even a single ICEYE Strip over Hajar would let you train a SAR-side detector that complements optical and might surface buried features invisible to Esri/Google.
- **Verdict:** **Add as an experimental layer.** If no UAE scene exists in open data, file a "data request" — ICEYE has occasionally tasked acquisitions for archaeological research with academic CC partners.

### 1.9 Other free programs checked and skipped

- **DigitalGlobe / Maxar GBDX** — sunset 2022, replaced by Vantor commercial.
- **GBIF / GeoNetwork archaeological imagery archives** — text and vector only, no rasters of interest.
- **HERE Maps** — has freemium APIs but satellite imagery is the same Maxar 30/50 cm shipped under expensive enterprise terms; satellite tile is not in the free Freemium tier as of latest pricing pages.

---

## 2 — Open-Source / Community Tile Sources

### 2.1 OpenAerialMap (OAM) — *4 sub-km² UAE tiles exist; none in Hajar*

- **Resolution:** 5 cm (most existing UAE tiles).
- **Cost:** Free. CC BY 4.0 — **fully open-source compatible.**
- **Access:** STAC + TMS via TiTiler. Catalog API: <https://api.openaerialmap.org/meta>. Browser: <https://map.openaerialmap.org/>.
- **UAE coverage as of 2026-05 (verified by direct API call):**
  | Title | Date | GSD | BBox | TMS |
  |---|---|---|---|---|
  | Al Wagan Detailed | 2021-01-23 | 0.02 m | 55.3–55.4 E, 23.6–23.6 N | `https://tiles.openaerialmap.org/600d0a2701e6c7000542b612/0/600d0a2701e6c7000542b613/{z}/{x}/{y}` |
  | Cedre Villas Strip | 2021-01-12 | 0.05 m | 55.4–55.4 E, 25.1–25.1 N | `https://tiles.openaerialmap.org/5fff0f65c46165000547372b/0/5fff0f65c46165000547372c/{z}/{x}/{y}` |
  | Al Ghail – 06/03/2021 | 2021-03-06 | 0.05 m | 56.1–56.1 E, 25.4–25.4 N | `https://tiles.openaerialmap.org/6202466c7b3a50000743047a/0/6202466c7b3a50000743047b/{z}/{x}/{y}` |
  | "Default Settings" (RAK villa) | 2018-09-25 | 0.05 m | 55.5–55.5 E, 25.1–25.1 N | `https://tiles.openaerialmap.org/5c1dbf628211cc00060769be/0/5c1dbf628211cc00060769bf/{z}/{x}/{y}` |
- **Verdict:** Al Ghail is **the closest to the Hajar AOI** (Ras Al Khaimah foothills) and is **5 cm UAV imagery** — vastly higher resolution than anything else in this entire document. **Integrate it as a per-tile preference override** even though it covers <1 km². This becomes a high-quality validation patch for your detector. Al Wagan (Liwa fringes) and Cedre / RAK villa are not in the AOI but the Al Wagan 2 cm strip is so sharp it's worth keeping as a sanity-check tile for any UAV-resolution work.
- **Future leverage:** OAM accepts uploads. If you ever fly a drone over a Hajar site for ground-truth, **upload to OAM** — it permanently expands the global open-source UAV imagery base and your project benefits from any future Hajar UAV contributors.

### 2.2 GitHub tile aggregators / proxies / downloaders worth knowing

| Repo | What it does | Why care |
|---|---|---|
| [`mapproxy/mapproxy`](https://github.com/mapproxy/mapproxy) | Production-grade tile proxy with cache, transforms, format conversion, WMTS/TMS/WMS endpoints, quadkey support (Bing). | If you stand up a self-hosted mosaic combining Esri + Google + OAM + Pléiades-Neo trial tiles, MapProxy is the right tool. |
| [`AliFlux/MapTilesDownloader`](https://github.com/AliFlux/MapTilesDownloader) | Python+GUI bulk downloader supporting Google, Bing, OSM, Esri, custom XYZ. | Quick way to add another tile source to your archive pipeline. |
| [`andolg/satellite-imagery-downloader`](https://github.com/andolg/satellite-imagery-downloader) | Bbox → PNG via web-mercator tile fetcher; supports any XYZ provider. | Drop-in alternative to your current acquisition script for a single AOI. |
| [`llgeek/Satellite-Aerial-Image-Retrieval`](https://github.com/llgeek/Satellite-Aerial-Image-Retrieval) | Bing-specific bbox downloader at max available resolution. | Pulls Bing imagery at max zoom for an AOI in one call. |
| [`apdevelop/tile-map-service`](https://github.com/apdevelop/tile-map-service) | .NET tile server multi-source with cache. | Alternative to MapProxy if .NET shop. |
| [`gumblex/cntms`](https://github.com/gumblex/cntms) | TMS reverse proxy w/ coordinate regularization. | Useful trick for Chinese providers (Tianditu, etc.). |
| [`hotosm/oam-api`](https://github.com/hotosm/oam-api) | OAM catalog API source. | Reference for adding STAC search to your pipeline. |
| [`Iconem/search-satellite-imagery`](https://github.com/Iconem/search-satellite-imagery) | Multi-provider archive search (UP42, Skywatch, EOS, OneAtlas) via their APIs. | Use this to comparison-shop tasking quotes for the Hajar AOI in one script. |
| [`maptiler/tileserver-php`](https://github.com/maptiler/tileserver-php) | PHP-hosted MBTiles + folder TMS w/ TileJSON. | Useful if you want your 7.7 GB archive served back as TMS for an interactive viewer. |

### 2.3 Community / crowd-source platforms

- **Soar.earth** — <https://soar.earth/>. User-contributed satellite, aerial, drone imagery; "super-map" model. ~800 maps + ~6,000 drone scenes globally. Worth searching for UAE / Oman uploads. License varies per upload. Free to browse, paid for upload monetization.
- **Mapillary** — <https://www.mapillary.com/>. Street-level only. Useful for ground-truthing watchtower sites you can drive to; not useful for top-down terrace / cairn detection.

### 2.4 No real "community high-res satellite mirror" exists

Repeated searches of GitHub / Reddit / r/gis turn up no community-maintained satellite tile mirror that aggregates multiple commercial providers for arbitrary AOIs. The de-facto "free high res" stack everyone falls back to is exactly what this project already uses: Esri World Imagery + Google + Bing. The tiering against ToS for bulk caching is a known grey area; the project's current ~8 GB local cache for non-commercial research falls within typical academic-tolerance norms but should not be republished as raw tiles.

---

## 3 — Commercial APIs with Researcher-Friendly Pricing

### 3.1 Mapbox Satellite — *good drop-in second opinion, similar resolution to existing*

- **Resolution:** 50 cm global; **30 cm in select regions** (10 M km² of fresh 30 cm Maxar/Vexcel — UAE coverage is partial). Zoom 16–21+ supported in select cities.
- **Cost:** Free tier ~50,000 tile requests / month (varies by product line). Beyond that, $0.50–$1 per 1,000 tile requests.
- **Access:** `https://api.mapbox.com/v4/mapbox.satellite/{z}/{x}/{y}.png?access_token=YOUR_TOKEN`. Raster Tiles API and Static Tiles API both work.
- **License:** Attribution mandatory ("© Mapbox", "© Maxar", "© OpenStreetMap", "Improve this map"). Permitted for academic / non-commercial display; mass downloading and republishing pixels is forbidden by ToS.
- **UAE coverage:** Yes; resolution varies — Dubai/Abu Dhabi 30 cm, Hajar Mountains likely 50 cm.
- **Integration:** Trivial. Add a `mapbox_satellite` provider to `01_imagery_acquisition.py`.
- **Verdict:** **Add as a 4th provider** for diversity. Treat it as comparable-resolution-to-Esri but with different underlying capture dates and processing — useful for change detection / dust-condition selection.

### 3.2 MapTiler Satellite — *strongest free-tier value*

- **Resolution:** Global 1–2 m/px; **locally to 8 cm/px**; imagery from 2021–2022.
- **Cost:** **Free tier** — generous quota, no card. Above free tier, session-priced ($25/month starting).
- **Access:** XYZ tile URL via MapTiler Cloud account.
- **License:** Attribution required. Non-commercial use covered by free tier.
- **UAE coverage:** Yes, with seamless global aerial mosaic.
- **Integration:** Drop-in XYZ.
- **Verdict:** **Add immediately.** Zero risk, zero cost, broadest fresh global aerial coverage in the freemium space. Listed as Action Item #2 in the executive summary.

### 3.3 Stadia Maps — *low-priority but free*

- **Resolution:** "Most populated areas <1 year old"; underlying source is third-party VHR.
- **Cost:** Free dev tier — 200,000 credits / month for non-commercial use.
- **Access:** Standard XYZ.
- **UAE coverage:** Global. Resolution in Hajar uncertain — likely 50 cm – 1 m.
- **Verdict:** **Add as 5th provider** but lower priority than MapTiler.

### 3.4 SentinelHub paid Pléiades quota — *only if Sentinel Hub research grant denied*

- **Pricing:** €100 for 11 km² Pléiades package = ~€9 / km² (cost scales with km² × number of acquisitions, so multi-date stacks compound).
- **Verdict:** Worse $/km² than Airbus OneAtlas direct (€3.80 / km² for archive). Use only if you want OGC API integration rather than GeoTIFF.

### 3.5 UP42 Marketplace — *good for comparison shopping*

- **Inventory:** Airbus + Vantor + Planet + Satellogic + SIIS + 21AT — 30 cm pansharpened down to 15 cm.
- **Pricing:** VHR archive (<1 m) generally $15–30 / km²; new tasking $40–60 / km². Maxar 30 cm archive ~$22.5 / km² with 25 km² minimum.
- **Hajar 2,100 km² cost estimate:**
  - WorldView 30 cm archive: ~$47,000.
  - Pléiades 50 cm archive: ~$8,000.
  - Satellogic 70 cm archive (newer, often discounted): ~$5,000–$10,000.
- **Verdict:** Use UP42 to **price-shop**, then place order with cheapest provider directly if relationship is better.

### 3.6 Planet direct ordering

- **PlanetScope 3 m archive:** ~$0.45 / km² (~$950 for the full 2,100 km² mosaic). Often free as part of Education program.
- **SkySat 50 cm archive:** ~$10 / km² (~$21,000 for the full AOI).
- **SkySat 50 cm tasking:** ~$15 / km² with daily minimum.
- **Verdict:** SkySat tasking is the cheapest path to "high resolution + recent capture", but the per-image $/km² doesn't beat Pléiades archive.

### 3.7 Direct pricing summary for 2,100 km² Hajar AOI

| Product | Resolution | Provider | Cost (archive) | Cost (tasking) |
|---|---|---|---|---|
| Sentinel-2 | 10 m | ESA | **Free** | — |
| Planet PlanetScope | 3 m | Planet | $950 / Free (E&R) | $1,500 |
| Satellogic | 70 cm | Satellogic | $5,000–$10,000 | $15,000 |
| Pléiades archive | 50 cm | Airbus | ~€8,000 | €15,000+ |
| SkySat archive | 50 cm | Planet | ~$21,000 | $31,500+ |
| WorldView / Pléiades Neo | 30 cm | Vantor / Airbus | $38,000–$47,000 | $80,000+ |
| Drone survey | 5–10 cm | Local contractor | — | $40k–$200k+ |

A targeted 50–80 km² hand-picked subset of priority polygons (rather than full AOI) collapses every line here by ~25×.

---

## 4 — Super-Resolution / Enhancement Techniques

### 4.1 `allenai/satlas-super-resolution` — *most production-ready*

- **Repo:** <https://github.com/allenai/satlas-super-resolution>.
- **Approach:** ESRGAN trained on Sentinel-2 → NAIP (US 1 m aerial) pairs.
- **Upsampling:** 4× (32×32 S2 chip → 128×128 super-res).
- **Resolution gain:** Sentinel-2 10 m → effective ~2.5 m.
- **Caveat:** Training set is USA-only; the model may **hallucinate buildings / trees** in landscapes that don't look like the USA. Hajar Mountains — bare rock, fan terraces, dry wadis — is firmly out-of-distribution. **Use the output as a visualisation aid and as additional input bands for a downstream detector that learns from the artifacts; do not use it as ground truth.**
- **Inference:** `python -m ssr.infer -opt ssr/options/infer_example.yml`; tile-grid stitching via `infer_grid.py`.
- **Integration:** Run on Sentinel-2 chips after candidate detection has narrowed AOI; serves as a second-look feature for the model.
- **Verdict:** **Wire up.** Low-cost, no licensing, complements existing Sentinel-2 pull from GEE.

### 4.2 RS-ESRGAN — *domain-specific to remote sensing*

- **Repo / page:** <https://luissalgueiro.github.io/rs-esrgan/>.
- **Approach:** ESRGAN variant trained on WorldView-Sentinel image pairs (5×).
- **Use:** S2 → ~2 m super-res.
- **Verdict:** Worth benchmarking against `satlas-super-resolution` on a hand-curated Hajar test patch. Comparable goals; different training set.

### 4.3 EESRGAN (edge-enhanced) — *specifically for small-object detection*

- **Repo:** <https://github.com/Jakaria08/EESRGAN>.
- **Approach:** Edge-enhanced super-res GAN with object detector end-to-end.
- **Why care:** Cairns, watchtowers, and individual falaj shafts are sub-pixel to few-pixel objects at the 0.3–0.6 m resolution this project currently uses. EESRGAN is one of the few SR models specifically designed to make small-object detection better, not just human-eye perception better.
- **Verdict:** **Highest-EV super-res direction for archaeological detection.** Worth a focused experiment.

### 4.4 SU-ESRGAN (2025) — *with uncertainty maps*

- **Paper:** <https://arxiv.org/abs/2508.00750>.
- **Why care:** Uncertainty map output — directly usable as a confidence weight on detection. Reduces the "is this a real artifact or a SR hallucination" problem.

### 4.5 Real-ESRGAN as generic upscaler — *for visualization only*

- **Repo:** <https://github.com/xinntao/Real-ESRGAN>.
- **Use:** Apply to 0.6 m Esri tiles → upscaled 0.15 m display for human-in-the-loop review. **Will hallucinate texture.** Acceptable for the human-review step, not for the training data.

### 4.6 Sentinel-2 multi-temporal super-resolution

- **Repo:** <https://github.com/sentinel-hub/multi-temporal-super-resolution>.
- **Approach:** Stack many S2 acquisitions over the same AOI, use temporal redundancy to upscale.
- **Verdict:** Hajar AOI has many cloud-free S2 acquisitions per year (>50 typical). Stacking is essentially free; this is the most principled non-hallucinatory path to gaining S2 resolution.

### 4.7 Curated reading list

- <https://github.com/Shaosifan/Remote-Sensing-Image-Super-Resolution-Papers>.
- <https://github.com/satellite-image-deep-learning/techniques> (general-purpose).

### 4.8 Pansharpening — *N/A unless you obtain pan + MS*

Pansharpening turns 1.2 m MS + 30 cm pan into 30 cm 4-band. Pléiades and Pléiades-Neo deliver both bands; if you order via OneAtlas or ESA TPM, **request the pansharpened "PMS" product** rather than separate pan + MS — pricing is identical and you get the full-resolution colour image.

---

## 5 — UAE-Specific Resources

### 5.1 Mohammed Bin Rashid Space Centre (MBRSC) / KhalifaSat — *0.7 m UAE satellite, but data not openly shared*

- **Resolution:** 0.7 m panchromatic, 2.98 m 4-band MS.
- **License model:** Data is provided to "local government entities and a number of commercial entities both locally and internationally" — **no public open data portal as of 2026.**
- **Path to access:** Direct partnership with MBRSC or an MBRSC partner (Khalifa University ENGEOS Lab, Sharjah Archaeology Authority, the local Antiquities and Heritage department in Ras Al Khaimah or Fujairah). A clearly framed open-source heritage-preservation pitch with public-good optics is plausibly fundable.
- **Action:** Email `info@mbrsc.ae` referencing the GitHub repo + open-source mission + UAE-domestic benefit. Best-case outcome: a free academic-style data agreement; worst-case: a quote.

### 5.2 Khalifa University ENGEOS Lab — *direct partnership candidate*

- **Why care:** Already publishing SAR + ML archaeology over Saruq Al-Hadid and Al Ain. Have access to commercial SAR (likely COSMO-SkyMed / TerraSAR-X / ICEYE) and clearly licensed pixels.
- **Action:** Email lab PI directly with the GitHub repo. Offer co-authorship / shared training data / open-source code in exchange for access to a single Hajar SAR acquisition. **Highest-EV outbound conversation in this whole document.**

### 5.3 Sharjah Archaeology Authority (SAA)

- **What they have:** Aerial / UAV-collected orthophotos and 3D models of structures in Sharjah Emirate, including parts of the Hajar. Internally archived; some shared via academic publications (Annual Sharjah Archaeology Vols. 13, 16).
- **Action:** Direct outreach via <https://saa.shj.ae/>. Same pitch — open-source heritage benefit, named credit, no commercial use.

### 5.4 UAE Federal Geographic Information Center (FGIC)

- **Status:** Has stated intent to provide a "digital national service for satellite images" — but as of 2026-05 the service is "coming soon" on the website.
- **Action:** `info@fgic.gov.ae`. Ask whether National Spatial Data Infrastructure includes an aerial orthophoto layer downloadable for research. May redirect to specific Emirate-level portals.

### 5.5 Bayanat (UAE Open Data Portal) and 1Map

- **Status:** Catalogues data references but the geospatial layers themselves are hosted at partner portals (Abu Dhabi Geospatial Portal, Ajman Geo Map, Ministry of Climate Change Environmental Geospatial Platform).
- **Verdict:** Worth a 30-minute crawl through <https://bayanat.ae/en/Geo-Data> looking for any "orthophoto", "aerial imagery", or "mosaic" dataset. Existing layers tend to be administrative boundaries, not pixels.

### 5.6 Sharjah Digital Department / MBRSC MoU (2024)

- **Why care:** Recent MoU between MBRSC and Sharjah Digital Department to strengthen GIS — there is appetite for inter-agency data flow. A request positioned as helping Sharjah's archaeology mandate is well-timed.

### 5.7 Aerial photography permits in the UAE — *if you commission drone work*

- Required permit: National Media Authority Aerial Photography Permit <https://www.nma.gov.ae/en/services/aerial-photography-permit-within-the-uae>.
- DCAA permits for Dubai airspace: <https://www.dcaa.gov.ae/services/aviation-safety-operations/aerial-filming>.
- Local contractor pricing: Falcon 3D, Falcon Survey, Accurate Survey, FEDS, SkyForce, Aries — quoted typically AED 8,000–25,000 per km² for full-RGB photogrammetry at 3–5 cm GSD with deliverable orthomosaic + DSM. **A targeted Hajar campaign of 10–20 km² over the very highest-priority polygons is in the AED 100K–400K (~$30K–$110K) range.**

### 5.8 Geopolitical restrictions for the Gulf

- **30 cm resolution is now legal globally** under the post-2014 US DoC ruling, including UAE. There is no Gulf-specific "shutter control" beyond standard US ITAR/EAR rules that affect Maxar pixels regardless of AOI.
- **Practical restriction:** Some Gulf government installations (Al Dhafra airbase, ADNOC sites) are pixel-redacted in commercial imagery — irrelevant for Hajar Mountains.
- **Local restriction:** Tasking new aerial imagery (drone or manned) over UAE requires the permits above; downloading existing satellite imagery requires nothing.

---

## 6 — Recommended Action Sequence

### Week 0 (this week)
1. Add **MapTiler Satellite** as a 4th XYZ provider in `01_imagery_acquisition.py`. ~2 hours of work. Free.
2. Pull and ingest the **4 OAM UAE tiles** (Al Wagan, Cedre, Al Ghail, RAK villa) as override-priority patches in the tile archive. ~2 hours. Free, CC BY 4.0.
3. Sign up for **Airbus OneAtlas free trial**. <https://oneatlas.airbus.com/free-trial>. ~10 minutes.
4. Hand-pick **10 priority sub-AOIs** totalling 50–80 km² where Pléiades-Neo 30 cm would change conclusions (well-known multi-period settlement clusters, falaj systems, contested-attribution cairn fields).
5. Burn the €500 trial credit on those polygons. Download as pansharpened Pléiades-Neo (`PMS`) GeoTIFF.

### Week 1–2
6. Apply for **Sentinel Hub sponsored research account** via `info@sentinel-hub.com` referencing the GitHub repo. Expect 1–3 weeks.
7. Apply for **Planet Education and Research Basic** via a university affiliation (formal or informal — UAEU / Khalifa / NYUAD / AUS / Sharjah have GIS labs; even an unpaid affiliation works if the PI agrees to be named on the application). Expect 3 weeks.
8. Stand up **`allenai/satlas-super-resolution`** inference on existing Sentinel-2 chips. Tile + stitch over the AOI. Treat output as an additional input feature for the detector, not as a label source.

### Week 2–4
9. Email **MBRSC** (`info@mbrsc.ae`) and **Khalifa University ENGEOS Lab** (PI to be identified from recent publications on Saruq Al-Hadid / Al Ain SAR work) with a one-page pitch. Outcome: at minimum a KhalifaSat scene or two; at best a SAR co-collection.
10. Email **Sharjah Archaeology Authority** offering open-source code reuse in exchange for any existing orthophoto layers over Sharjah-Emirate Hajar.

### Month 2 onward
11. If Sentinel Hub sponsored quota is approved: stream **Pléiades 50 cm** over a broader sub-set (probably 100–300 km² depending on quota) and merge with the trial Pléiades-Neo polygons.
12. If a European co-PI is found, file an **ESA TPM Project Proposal** for full-AOI Pléiades 50 cm archive. This is the only realistic path to free 50 cm over the full 2,100 km².
13. Run **EESRGAN** and **SU-ESRGAN** experiments comparing object-detection F1 vs. the un-super-resolved baseline on a held-out Hajar test patch. Publish results in the repo's `RESEARCH_NOTES.md`.

### Month 3+ (if budgeted)
14. Place a small **Pléiades archive order via UP42 or OneAtlas** for 100–300 km² of the highest-value polygons (~€400–€1,200). This is meaningful but optional.
15. Commission a **5 cm drone survey** over the 2–5 most archaeologically significant sub-AOIs (~10 km² total, ~AED 80K–200K) for ground truth.
16. Investigate **direct MBRSC data purchase** at 0.7 m KhalifaSat if academic / no-cost route stalls.

---

## Appendix — Bookmarks and Endpoints

| Resource | URL |
|---|---|
| Planet E&R Program | <https://www.planet.com/industries/education-and-research/> |
| Vantor (Maxar) Open Data | <https://vantor.com/company/open-data-program> + STAC `https://maxar-opendata.s3.amazonaws.com/events/catalog.json` |
| ESA TPM | <https://earth.esa.int/eogateway/missions/third-party-missions> |
| Pléiades ESA archive (fast reg.) | <https://earth.esa.int/eogateway/catalog/pleiades-esa-archive> |
| WorldView ESA archive | <https://earth.esa.int/eogateway/catalog/worldview-esa-archive> |
| Copernicus Data Space | <https://dataspace.copernicus.eu/> |
| Sentinel Hub | <https://www.sentinel-hub.com/> |
| Airbus OneAtlas trial | <https://oneatlas.airbus.com/free-trial> |
| ICEYE Open Data | <https://www.iceye.com/open-data-initiative> + <https://registry.opendata.aws/iceye-opendata/> |
| Mapbox Satellite API | `https://api.mapbox.com/v4/mapbox.satellite/{z}/{x}/{y}.png?access_token=…` |
| MapTiler Cloud | <https://www.maptiler.com/cloud/> |
| Stadia Maps | <https://stadiamaps.com/> |
| OpenAerialMap | <https://map.openaerialmap.org/> + API `https://api.openaerialmap.org/meta` |
| OAM-API source | <https://github.com/hotosm/oam-api> |
| MapProxy | <https://github.com/mapproxy/mapproxy> |
| Soar.earth | <https://soar.earth/> |
| `satlas-super-resolution` | <https://github.com/allenai/satlas-super-resolution> |
| RS-ESRGAN | <https://luissalgueiro.github.io/rs-esrgan/> |
| EESRGAN | <https://github.com/Jakaria08/EESRGAN> |
| `Iconem/search-satellite-imagery` | <https://github.com/Iconem/search-satellite-imagery> |
| MBRSC | <https://www.mbrsc.ae/> |
| Khalifa University ENGEOS | <https://www.ku.ac.ae/> |
| Sharjah Archaeology Authority | <https://saa.shj.ae/> |
| FGIC | <https://fgic.gov.ae/> |
| Bayanat | <https://bayanat.ae/> |
| UAE drone permit | <https://www.nma.gov.ae/en/services/aerial-photography-permit-within-the-uae> |

---

## Appendix — Sample Code Snippets

### Add MapTiler Satellite to the tile pipeline

```python
# 01_imagery_acquisition.py — add a new provider
TILE_PROVIDERS["maptiler_satellite"] = {
    "url": "https://api.maptiler.com/tiles/satellite-v2/{z}/{x}/{y}.jpg?key=" + os.environ["MAPTILER_KEY"],
    "attribution": "© MapTiler © OpenStreetMap contributors",
    "max_zoom": 20,
    "min_zoom": 0,
    "license": "MapTiler Cloud Free Tier (non-commercial)",
}
```

### Fetch the 4 UAE OpenAerialMap tiles

```python
import requests

UAE_OAM = [
    {"name": "al_wagan", "tms": "https://tiles.openaerialmap.org/600d0a2701e6c7000542b612/0/600d0a2701e6c7000542b613/{z}/{x}/{y}", "gsd": 0.02},
    {"name": "cedre_villas", "tms": "https://tiles.openaerialmap.org/5fff0f65c46165000547372b/0/5fff0f65c46165000547372c/{z}/{x}/{y}", "gsd": 0.05},
    {"name": "al_ghail",   "tms": "https://tiles.openaerialmap.org/6202466c7b3a50000743047a/0/6202466c7b3a50000743047b/{z}/{x}/{y}", "gsd": 0.05},
    {"name": "rak_villa",  "tms": "https://tiles.openaerialmap.org/5c1dbf628211cc00060769be/0/5c1dbf628211cc00060769bf/{z}/{x}/{y}", "gsd": 0.05},
]
# OAM tiles are CC BY 4.0 — derivatives are unrestricted with attribution.
```

### Find all OAM imagery for a UAE bbox

```bash
curl 'https://api.openaerialmap.org/meta?bbox=55.0,22.5,57.0,26.5&limit=200' | jq '.results[] | {title, gsd, license, tms: .tms, bbox: .bbox}'
```

### Search Pléiades archive scenes via OneAtlas

```python
# https://api.oneatlas.airbus.com/guides/oneatlas-data/g-about/
# After signing up for free trial, use the Search API to find archive scenes
# over Hajar polygons before spending the €500 credit.
import requests
ONE_ATLAS_KEY = os.environ["ONEATLAS_API_KEY"]
search = requests.post(
    "https://search.foundation.api.oneatlas.airbus.com/api/v2/opensearch",
    headers={"Authorization": f"Bearer {ONE_ATLAS_KEY}"},
    json={
        "bbox": [55.5, 24.5, 56.5, 25.8],   # Hajar
        "constellation": ["PNEO"],          # Pléiades Neo
        "acquisitionDate": "[2023-01-01T00:00:00Z,2026-05-01T00:00:00Z]",
        "cloudCover": "[0,15]",
        "incidenceAngle": "[0,20]",
    },
).json()
```

### Run Satlas super-res on Sentinel-2 chip

```bash
# https://github.com/allenai/satlas-super-resolution
git clone https://github.com/allenai/satlas-super-resolution
cd satlas-super-resolution
pip install -r requirements.txt
# Download a pretrained ESRGAN 8x-S2 weight from the GCS link in the README
python -m ssr.infer -opt ssr/options/infer_example.yml
# For tile stitching across the whole Hajar AOI:
python -m ssr.infer_grid -opt ssr/options/infer_grid_example.yml
```
