# Outreach dashboard data

These files feed `outreach.html`. They cover Long Beach's 107 census tracts (2020) and 2,432 community places. Built 2026-12-24.

| File | Contents |
|---|---|
| `lb_outreach_tracts.geojson` | One polygon per tract. Fields: CalEnviroScreen 5.0 percentiles and values, the SB 535 and DWR designations, Caltrans Equity Index shares, place counts, and the outreach priority. |
| `lb_outreach_tracts.csv` | The same fields without geometry, highest priority first. |
| `lb_community_places.geojson` | Points for open schools, child care, clinics, pharmacies, food stores and pantries, libraries, community centers, parks, banks, and bus and rail stops. |
| `lb_state_highways.geojson` | State highway routes within 1.5 km of the city. |
| `lb_eqi_priority_blocks.geojson` | Census blocks in Caltrans's EQI Transportation-Based Priority Populations, merged into areas. |
| `summary.json` | Totals used by the page, and the list of changes found by the yearly refresh. |

## Tract fields

| Field | Meaning |
|---|---|
| `geoid`, `tract` | Census tract GEOID (11 characters) and tract number |
| `district` | Long Beach council district holding most of the tract |
| `in_city` | Share of the tract's area inside the city. A tract is included if at least half of it is inside. |
| `pop` | Residents (ACS 2020–2024, as used by CalEnviroScreen 5.0) |
| `ces`, `pollution`, `popchar` | CalEnviroScreen 5.0 percentiles: the overall score, pollution burden and population characteristics |
| `ozone`, `pm25`, `diesel`, `pest`, `toxrel`, `traffic`, `water`, `lead`, `cleanups`, `gw`, `hazwaste`, `iwb`, `smats`, `solid` | Percentiles for the 14 pollution indicators. `smats` is "small air toxic sites": emission sources plus oil and gas wells. |
| `asthma`, `lbw`, `cvd`, `diabetes`, `edu`, `ling`, `pov`, `unemp`, `housing` | Percentiles for the 9 population indicators |
| `*_v` | The same 9 population indicators as values: a rate per 10,000 (`asthma`, `cvd`) or a percentage |
| `kids`, `seniors`, `latino`, `white`, `black`, `native`, `asian`, `pacific`, `multi` | Percentage of residents: under 10, 65 and over, and by race and ethnicity |
| `dac` | SB 535 disadvantaged community type (CalEPA, 2026); blank if not designated |
| `dwr_dac`, `mhi` | Median household income below 80% of the state's (DWR, 2023), and that median income |
| `eqi_tbpp`, `eqi_traffic`, `eqi_access`, `eqi_low` | Share of residents in blocks that Caltrans's Equity Index flags. The four flags are: Transportation-Based Priority Populations, high traffic exposure, poor access to destinations, and low income. |
| `hazards`, `health` | Number of pollution and population indicators at or above the 90th percentile statewide |
| `places` | Community places in the tract, by category |
| `tier` | Outreach priority. See the next section. |

All percentiles compare each tract with every tract in California, on a 0–100 scale. Missing values are blank. Five tracts have no overall CalEnviroScreen score: four special-use tracts (9800 series) with few or no residents, and one tract with too little health and income data. Their pollution percentiles are still included.

## Outreach priority

The tiers use the state's own designations and the count of high hazards:

1. **Priority 1:** an SB 535 disadvantaged community whose CalEnviroScreen 5.0 score is in the top 10% statewide.
2. **Priority 2:** any other SB 535 disadvantaged community.
3. **Watch:** not designated, but any one of:
   - three or more pollution indicators in the top 10%;
   - a DWR income-based disadvantaged community;
   - at least half its residents in EQI priority blocks.
4. **Citywide:** every other tract.

The tiers are a starting point for planning, not a judgment about any neighborhood.

## Sources and licenses

| Data | Source | License |
|---|---|---|
| CalEnviroScreen 5.0 | Office of Environmental Health Hazard Assessment (OEHHA) | California public data |
| SB 535 disadvantaged communities, 2026 | California Environmental Protection Agency (CalEPA) | California public data |
| Disadvantaged communities by income, 2023 | California Department of Water Resources (DWR) | California public data |
| Equity Index v1.0, State Highway System | California Department of Transportation (Caltrans) | California public data |
| Schools, child care, licensed health facilities | California Departments of Education, Social Services, and Public Health | California public data |
| Private schools, colleges, SNAP retailers, health centers, pharmacies, libraries, banks, credit unions | NCES, USDA, HRSA, CMS, IMLS, FDIC, NCUA | Public domain (U.S. federal) |
| Transit stops | Transit agency schedules, compiled by Caltrans and the California Integrated Travel Project | California public data |
| Parks | California Protected Areas Database (CPAD), GreenInfo Network, www.calands.org | CC BY 4.0 |
| Community centers, laundromats, some clinics and food stores | © OpenStreetMap contributors | Open Database License (ODbL) 1.0 |

`lb_community_places.geojson` includes OpenStreetMap data. It is shared here under the ODbL: anyone who reuses it must credit "© OpenStreetMap contributors" and keep the data open.

## Keeping it current

The community places are refreshed from their sources every December; the first refresh after this build is due December 2027. CalEnviroScreen and the SB 535 designations change when the state releases new versions.

To rebuild after an update, run the build with ArcGIS Pro's Python. Pass it the statewide equity-layers geodatabase (`CA_Equity_Layers.gdb`), which bundles all the state sources above:

```
"C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe" -I -X utf8 -B _build_outreach.py <path to CA_Equity_Layers.gdb>
```

The build:
- uses the council districts in `data/code-enforcement/lb_council_districts.geojson` as the city boundary;
- rewrites the files in this folder and changes nothing else.

Closures, moves and new places found by a refresh are listed in `summary.json` and appear on the page's watch list.
