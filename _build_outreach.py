"""Build the data behind outreach.html (the Outreach dashboard).

usage, with ArcGIS Pro's Python:
  "C:\\Program Files\\ArcGIS\\Pro\\bin\\Python\\envs\\arcgispro-py3\\python.exe" -I -X utf8 -B _build_outreach.py <CA_Equity_Layers.gdb>

Input: the statewide CA_Equity_Layers geodatabase. It holds CalEnviroScreen 5.0 (OEHHA), the SB 535
disadvantaged communities designated in 2026 (CalEPA), DWR's 2023 income-based disadvantaged
communities, Caltrans's Equity Index (EQI v1.0) census blocks, the State Highway System, and a
statewide layer of community destinations compiled from public sources.

Long Beach is the union of data/code-enforcement/lb_council_districts.geojson. A 2020 census tract
belongs to Long Beach if at least half its area is inside the city, and to the council district that
holds most of it. Nothing is read from the internet. Output goes to data/outreach/.
"""
import csv
import datetime
import json
import os
import shutil
import sys
import tempfile
from collections import Counter, defaultdict

import arcpy

HERE = os.path.dirname(os.path.abspath(__file__))
GDB = os.path.abspath(sys.argv[1])
OUT = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(HERE, "data", "outreach")
DIST = os.path.join(HERE, "data", "code-enforcement", "lb_council_districts.geojson")
WGS84 = arcpy.SpatialReference(4326)
arcpy.env.overwriteOutput = True
arcpy.env.geographicTransformations = "WGS_1984_(ITRF00)_To_NAD_1983"

# Pollution burden indicators: key, CalEnviroScreen percentile field
POLLUTION = [("ozone", "Ozone_Pctl"), ("pm25", "PM2_5_Pctl"), ("diesel", "Diesel_PM_Pctl"), ("pest", "Pesticides_Pctl"),
             ("toxrel", "Tox_Rel_Pctl"), ("traffic", "Traffic_Pctl"), ("water", "DrinkingWaterPctl"), ("lead", "Lead_Pctl"),
             ("cleanups", "Cleanups_Pctl"), ("gw", "GW_Threats_Pctl"), ("hazwaste", "Haz_Waste_Pctl"), ("iwb", "ImpWaterBodPctl"),
             ("smats", "SmATS_Pctl"), ("solid", "SolidWastePctl")]
# Population characteristics: key, percentile field, value field
PEOPLE = [("asthma", "Asthma_Pctl", "asthma"), ("lbw", "LowBirthW_Pctl", "Low_Birth_Weight"), ("cvd", "CVD_Pctl", "Cardiovascular"),
          ("diabetes", "DiabetesPctl", "diabetes"), ("edu", "Education_Pctl", "Education"), ("ling", "Linguistic_Pctl", "Linguistic_Isol"),
          ("pov", "Poverty_Pctl", "Poverty"), ("unemp", "Unemploy_Pctl", "Unemployment"), ("housing", "HousBurd_Pctl", "HousBurd")]
DEMOG = [("kids", "pop_und10"), ("seniors", "pop_ov64"), ("latino", "Hispanic"), ("white", "white"), ("black", "black"),
         ("native", "Native_American"), ("asian", "asian"), ("pacific", "Pacific_Islander"), ("multi", "Other_Multiple")]
HIGH = 90           # a "high" indicator: at or above the 90th statewide percentile
OPEN = ("Active", "Temporarily closed")
INTERSTATES = {5, 8, 10, 15, 40, 80, 105, 110, 205, 210, 215, 238, 280, 380, 405, 505, 580, 605, 680, 710, 780, 805, 880, 980}
US_ROUTES = {6, 50, 95, 97, 101, 199, 395}


def num(v, nd=1):
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if v < 0 else round(v, nd)


def rnd(c, nd=5):
    if isinstance(c[0], (int, float)):
        return [round(c[0], nd), round(c[1], nd)]
    out = [rnd(x, nd) for x in c]
    if out and isinstance(out[0][0], (int, float)):            # a ring or line: drop repeated points
        out = [p for i, p in enumerate(out) if i == 0 or p != out[i - 1]]
    return out


def geojson(geom):
    g = geom.__geo_interface__
    return {"type": g["type"], "coordinates": rnd(g["coordinates"])}


def write_fc(path, feats):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, separators=(",", ":"), ensure_ascii=False)
    return os.path.getsize(path)


def tier(p):
    """Outreach priority, from the state's own designations and the count of high hazards."""
    # 1: SB 535 disadvantaged community in the top 10% statewide on CalEnviroScreen 5.0
    # 2: any other SB 535 disadvantaged community
    # 3: watch: not designated, but 3+ hazards in the top 10%, a DWR income-based DAC,
    #    or at least half its residents in Caltrans EQI priority blocks
    # 4: everywhere else
    dac = bool(p["dac"])
    if dac and (p["ces"] or 0) >= HIGH:
        return 1
    if dac:
        return 2
    if p["hazards"] >= 3 or p["dwr_dac"] or (p["eqi_tbpp"] or 0) >= 0.5:
        return 3
    return 4


def main():
    tmp = tempfile.mkdtemp(prefix="outreach_")
    W = os.path.join(tmp, "w.gdb")
    arcpy.management.CreateFileGDB(tmp, "w.gdb")
    g = lambda n: os.path.join(GDB, n)
    w = lambda n: os.path.join(W, n)
    try:
        # Long Beach and its council districts, in the package's California Albers
        arcpy.conversion.JSONToFeatures(DIST, w("dist_wgs"), "POLYGON")
        arcpy.management.Project(w("dist_wgs"), w("dist"), arcpy.Describe(g("CES50_Results")).spatialReference)
        arcpy.management.Dissolve(w("dist"), w("city"))

        # tracts: share of each tract's area in each council district
        arcpy.analysis.TabulateIntersection(g("CES50_Results"), "tract", w("dist"), w("tab"), "COUNCIL_NUMBER")
        share, best = defaultdict(float), {}
        for t, d, pct in arcpy.da.SearchCursor(w("tab"), ["tract", "COUNCIL_NUMBER", "PERCENTAGE"]):
            share[t] += pct
            if t not in best or pct > best[t][1]:
                best[t] = (int(float(d)), pct)
        keep = {t for t, s in share.items() if s >= 50}
        geoid = lambda t: str(int(t)).zfill(11)

        dac = {geoid(t): typ for t, typ in arcpy.da.SearchCursor(g("SB535_DAC_2026_Tracts"), ["tract", "dac_type"]) if t in keep}
        dwr = {k: (v, m) for k, v, m in arcpy.da.SearchCursor(g("DWR_Income_DAC_2023_Tracts"), ["GEOID20", "DAC23", "MHI23"])}
        ids = {geoid(t) for t in keep}

        # Caltrans EQI v1.0, from census blocks to tracts: the share of residents in screened blocks
        eqi = defaultdict(Counter)
        flds = ["GEOID20", "POP20", "TBPP_SCREEN", "TRAFFIC_EXPOSURE_SCREEN", "ACCESS_TO_DESTINATIONS_SCREEN", "LOW_INCOME_INDICATOR"]
        for gid, pop, tbpp, trf, acc, low in arcpy.da.SearchCursor(g("EQI_v1_Blocks"), flds, "COUNTYFP20 = '037'"):
            t = gid[:11]
            if t in ids:
                pop = pop or 0
                c = eqi[t]
                c["pop"] += pop
                c["tbpp"] += pop if tbpp == "Yes" else 0
                c["traffic"] += pop if trf == "Yes" else 0
                c["access"] += pop if acc == "Yes" else 0
                c["low"] += pop if low == "Yes" else 0
        share_of = lambda c, k: round(c[k] / c["pop"], 3) if c["pop"] else None

        # EQI priority blocks inside Long Beach tracts, merged into areas for the map
        lyr = arcpy.management.MakeFeatureLayer(g("EQI_v1_Blocks"), "eqi_lyr", "COUNTYFP20 = '037' AND TBPP_SCREEN = 'Yes'")
        arcpy.management.CopyFeatures(lyr, w("tbpp_all"))
        arcpy.management.AddField(w("tbpp_all"), "tr", "TEXT", field_length=11)
        with arcpy.da.UpdateCursor(w("tbpp_all"), ["GEOID20", "tr"]) as cur:
            for gid, _ in cur:
                if gid[:11] in ids:
                    cur.updateRow([gid, gid[:11]])
                else:
                    cur.deleteRow()
        arcpy.management.Dissolve(w("tbpp_all"), w("tbpp"), multi_part="SINGLE_PART")

        # community destinations inside the city
        lyr = arcpy.management.MakeFeatureLayer(g("Walk_Destinations"), "wd_lyr",
                                                "status IN ('Active', 'Temporarily closed') AND (dup_of IS NULL OR dup_of = '')")
        arcpy.management.SelectLayerByLocation(lyr, "INTERSECT", w("city"))
        arcpy.analysis.SpatialJoin(lyr, w("dist"), w("places"), "JOIN_ONE_TO_ONE", "KEEP_ALL", match_option="INTERSECT")

        # changes found by the annual refresh (closures, moves, new places) inside the city
        lyr = arcpy.management.MakeFeatureLayer(g("Destination_Changes"), "chg_lyr")
        arcpy.management.SelectLayerByLocation(lyr, "INTERSECT", w("city"))
        changes = [dict(zip(["date", "change", "category", "subtype", "name", "before", "after"], r)) for r in
                   arcpy.da.SearchCursor(lyr, ["refresh_date", "change_type", "category", "subtype", "name", "old_value", "new_value"])]
        for c in changes:
            c["date"] = c["date"].date().isoformat() if hasattr(c["date"], "date") else c["date"]

        # state highways within 1.5 km of the city
        arcpy.analysis.Buffer(w("city"), w("city_buf"), "1500 Meters")
        arcpy.analysis.Clip(g("SHN_Routes"), w("city_buf"), w("shn_clip"))
        arcpy.management.Dissolve(w("shn_clip"), w("shn"), ["RouteNum", "RouteSuffix"], multi_part="MULTI_PART")
        arcpy.cartography.SimplifyLine(w("shn"), w("shn_s"), "POINT_REMOVE", "8 Meters")

        os.makedirs(OUT, exist_ok=True)
        sizes = {}

        # ---- tracts
        flds = (["tract", "SHAPE@", "Population", "ZIP", "ApproxLoc", "CIscoreP", "Pollution_Pctl", "PopCharPctl"]
                + [f for _, f in POLLUTION] + [f for _, f, _ in PEOPLE] + [v for _, _, v in PEOPLE] + [f for _, f in DEMOG])
        tracts = []
        for r in arcpy.da.SearchCursor(g("CES50_Results"), flds, spatial_reference=WGS84):
            if r[0] not in keep:
                continue
            row = dict(zip(flds, r))
            gid = geoid(row["tract"])
            code = gid[5:]
            p = {"geoid": gid, "tract": str(int(code[:4])) + ("." + code[4:] if code[4:] != "00" else ""),
                 "district": best[row["tract"]][0], "in_city": round(min(share[row["tract"]], 100) / 100, 2),
                 "pop": int(row["Population"] or 0), "zip": str(row["ZIP"] or ""), "place": row["ApproxLoc"] or "",
                 "ces": num(row["CIscoreP"]), "pollution": num(row["Pollution_Pctl"]), "popchar": num(row["PopCharPctl"])}
            for k, f in POLLUTION:
                p[k] = num(row[f])
            for k, f, v in PEOPLE:
                p[k] = num(row[f])
                p[k + "_v"] = num(row[v], 2)
            for k, f in DEMOG:
                p[k] = num(row[f])
            p["dac"] = dac.get(gid, "")
            d = dwr.get(gid)
            p["dwr_dac"] = bool(d and d[0] == "Y")
            p["mhi"] = int(d[1]) if d and d[1] and d[1] > 0 else None
            c = eqi.get(gid, Counter())
            p["eqi_tbpp"], p["eqi_traffic"], p["eqi_access"], p["eqi_low"] = (share_of(c, k) for k in ("tbpp", "traffic", "access", "low"))
            p["hazards"] = sum(1 for k, _ in POLLUTION if (p[k] or 0) >= HIGH)
            p["health"] = sum(1 for k, _, _ in PEOPLE if (p[k] or 0) >= HIGH)
            p["tier"] = tier(p)
            tracts.append({"type": "Feature", "properties": p, "geometry": geojson(row["SHAPE@"])})
        tracts.sort(key=lambda f: f["properties"]["geoid"])

        # ---- places
        pf = ["SHAPE@XY", "dest_id", "name", "category", "subtype", "tier", "address", "zip", "tract_geoid", "status", "source", "COUNCIL_NUMBER"]
        places, per_tract = [], defaultdict(Counter)
        for (xy, did, name, cat, sub, tr, addr, z, tg, st, src, cd) in arcpy.da.SearchCursor(w("places"), pf, spatial_reference=WGS84):
            q = {"id": did, "n": name or sub, "c": cat, "s": sub, "v": 1 if tr == "Vital" else 0, "a": addr or "", "z": z or "",
                 "g": tg or "", "d": int(float(cd)) if cd else None, "src": src}
            if st != "Active":
                q["st"] = st
            places.append({"type": "Feature", "properties": q, "geometry": {"type": "Point", "coordinates": [round(xy[0], 5), round(xy[1], 5)]}})
            per_tract[tg][cat] += 1
        places.sort(key=lambda f: (f["properties"]["c"], f["properties"]["s"], f["properties"]["n"]))
        for f in tracts:
            p = f["properties"]
            p["places"] = dict(per_tract.get(p["geoid"], {}))

        # ---- highways and EQI areas
        hw = []
        for num_, suf, shp in arcpy.da.SearchCursor(w("shn_s"), ["RouteNum", "RouteSuffix", "SHAPE@"], spatial_reference=WGS84):
            n = int(num_)
            label = ("I-" if n in INTERSTATES else "US " if n in US_ROUTES else "SR-") + str(n) + (suf or "").strip(" .")
            hw.append({"type": "Feature", "properties": {"route": label}, "geometry": geojson(shp)})
        eqi_areas = [{"type": "Feature", "properties": {}, "geometry": geojson(shp)}
                     for (shp,) in arcpy.da.SearchCursor(w("tbpp"), ["SHAPE@"], spatial_reference=WGS84)]

        sizes["lb_outreach_tracts.geojson"] = write_fc(os.path.join(OUT, "lb_outreach_tracts.geojson"), tracts)
        sizes["lb_community_places.geojson"] = write_fc(os.path.join(OUT, "lb_community_places.geojson"), places)
        sizes["lb_state_highways.geojson"] = write_fc(os.path.join(OUT, "lb_state_highways.geojson"), hw)
        sizes["lb_eqi_priority_blocks.geojson"] = write_fc(os.path.join(OUT, "lb_eqi_priority_blocks.geojson"), eqi_areas)

        # ---- the outreach list as a spreadsheet-friendly CSV
        cols = (["geoid", "tract", "district", "tier", "dac", "dwr_dac", "pop", "ces", "pollution", "popchar", "hazards", "health"]
                + [k for k, _ in POLLUTION] + [k for k, _, _ in PEOPLE] + [k + "_v" for k, _, _ in PEOPLE]
                + [k for k, _ in DEMOG] + ["mhi", "eqi_tbpp", "eqi_traffic", "eqi_access", "eqi_low", "zip", "in_city"]
                + ["places_" + c for c in sorted({c for f in tracts for c in f["properties"]["places"]})])
        with open(os.path.join(OUT, "lb_outreach_tracts.csv"), "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh)
            wr.writerow(cols)
            for f in sorted(tracts, key=lambda f: (f["properties"]["tier"], -(f["properties"]["ces"] or 0))):
                p = f["properties"]
                wr.writerow([p["places"].get(c[7:], 0) if c.startswith("places_") else p.get(c) for c in cols])
        sizes["lb_outreach_tracts.csv"] = os.path.getsize(os.path.join(OUT, "lb_outreach_tracts.csv"))

        P = [f["properties"] for f in tracts]
        summary = {
            "built": datetime.date.today().isoformat(),
            "tracts": len(P), "population": sum(p["pop"] for p in P),
            "dac_tracts": sum(1 for p in P if p["dac"]), "dac_population": sum(p["pop"] for p in P if p["dac"]),
            "dac_types": dict(Counter(p["dac"] for p in P if p["dac"])),
            "dwr_dac_tracts": sum(1 for p in P if p["dwr_dac"]),
            "tiers": dict(sorted(Counter(p["tier"] for p in P).items())),
            "places": len(places), "places_by_category": dict(Counter(f["properties"]["c"] for f in places)),
            "highways": sorted({f["properties"]["route"] for f in hw}),
            "eqi_areas": len(eqi_areas),
            "changes": changes,
            "files": sizes,
        }
        with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=1, ensure_ascii=False)
        print(json.dumps({k: v for k, v in summary.items() if k != "changes"}, indent=1), "\nchanges:", len(changes))
    finally:
        arcpy.management.ClearWorkspaceCache()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
