import csv
import json
import math
import os
import re

from verify_coords_api import (
    calc_km,
    load_cache,
    norm_gov,
    upper_egypt_govs,
)

base_dir = os.path.dirname(os.path.abspath(__file__))
raw_dir = os.path.join(base_dir, "raw_inputs")
out_dir = os.path.join(base_dir, "outputs")
ref_master = "/home/yousefmahmoudali/Desktop/GradII/datasets/facilities_sorted_by_governorate.csv"
ref_routing = "/home/yousefmahmoudali/Desktop/GradII/datasets/maternal_facilities_routing_ready.csv"

gov_order = ["Beni Suef", "Minya", "Assiut", "Sohag", "Qena", "Luxor", "Aswan"]

# mohp centroid rows snapped to their matching scraped rooftop rows in raw_facilities_en.csv
mohp_snaps = {
    "CE00055": "CE00496",
    "CE00056": "CE00209",
    "CE00057": "CE00218",
    "CE00058": "CE00501",
    "CE00059": "CE00580",
    "CE00060": "CE00158",
    "CE00054": "CE00139",
    "CE00061": "CE00146",
    "CE00064": "CE00828",
    "CE00067": "CE00982",
    "CE00069": "CE01114",
    "CE00070": "CE01057",
    "CE00071": "CE00994",
    "CE00072": "CE01101",
    "CE00073": "CE01097",
    "CE00074": "CE01082",
    "CE00075": "CE01955",
    "CE00100": "CE01936",
    "CE00101": "CE01938",
    "CE00102": "CE01704",
    "CE00103": "CE01645",
    "CE00104": "CE01617",
    "CE00105": "CE01006",
    "CE00107": "CE01572",
    "CE00108": "CE01534",
    "CE00124": "CE01643",
    "CE00125": "CE00035",
    "CE00126": "CE01636",
    "CE00127": "CE01881",
    "CE00128": "CE01868",
    "CE00129": "CE01844",
    "CE00133": "CE01365",
    "CE00081": "CE01147",
    "CE00082": "CE01280",
    "CE00084": "CE01977",
    "CE00085": "CE01332",
    "CE00086": "CE00797",
    "CE00087": "CE01224",
    "CE00089": "CE01958",
    "CE00090": "CE01229",
    "CE00091": "CE01463",
    "CE00092": "CE01137",
    "CE00094": "CE01154",
    "CE00112": "CE00275",
    "CE00113": "CE01632",
    "CE00114": "CE00892",
    "CE00115": "CE00022",
    "CE00116": "CE01571",
}

# coordinates fixed via arcgis + photon + plus code verification
api_coord_fixes = {
    "CE00245": (30.9737180, 28.7401713, "El Alamein", None, "unswapped lat/lon via plus code XPFR+F3M"),
    "CE00256": (30.8226343, 29.0277901, "North Coast", None, "unswapped lat/lon via plus code R2FH+343"),
    "CE00260": (30.8283301, 28.8802641, "El Alamein", None, "unswapped lat/lon via plus code RVHJ+FQ4"),
    "CE00588": (
        28.4930060,
        30.8075820,
        "Beni Mazar",
        "Al-Hurriya Street, Madinet Bani Mazar, Beni Mazar, Minya Governorate 2536057, Egypt",
        "arcgis + photon verified in Bani Mazar, Minya",
    ),
    "CE01979": (26.8854760, 31.3201770, "El Ghanayem", None, "arcgis verified Al Ghanayem Central rooftop"),
    "CE01980": (27.0642490, 31.3504610, "Sahel Selim", None, "arcgis verified Sahel Selim Central rooftop"),
    "CE01976": (26.9649010, 31.3833490, "Sodfa", None, "arcgis verified Sidfa Central rooftop"),
    "CE01981": (26.2791930, 32.0580600, "Dar El Salam", None, "arcgis verified Dar El Salam Central rooftop"),
    "CE01978": (26.8968420, 31.4420930, "Tima", None, "arcgis verified Tima Central rooftop"),
    "CE00088": (
        26.7004930,
        31.6007260,
        "Al Maragha",
        "Al Maragha Central Hospital, Al Maragha, Sohag Governorate, Egypt",
        "arcgis score 100 Al Maragha Central rooftop",
    ),
    "CE02000": (
        26.7639780,
        31.5044230,
        "Tahta",
        "Army Street (Al-Jaish St.), Tahta, Sohag Governorate, Egypt",
        "arcgis score 98 + photon verified Dar Al Shifa Tahta",
    ),
    "CE00106": (
        26.0918160,
        32.4258930,
        "Al Waqf",
        "Central Hospital Street (Republic St.), Al Waqf, Qena Governorate, Egypt",
        "photon + arcgis verified Al Waqf Central Hospital",
    ),
    "CE01942": (
        26.0918160,
        32.4258930,
        "Al Waqf",
        "Central Hospital Street (Republic St.), Al Waqf, Qena Governorate, Egypt",
        "photon + arcgis verified Al Waqf Central Hospital",
    ),
    "CE01553": (
        25.9958910,
        32.8103060,
        "Qift",
        "Al-Jaish St., Madinet Qaft, Qift, Qena Governorate 1442132, Egypt",
        "arcgis verified Qift Teaching Hospital rooftop",
    ),
    "CE00013": (
        25.7395070,
        32.7619540,
        "New Thebes",
        "New Thebes (New Tiba City), Luxor Governorate, Egypt",
        "arcgis + photon verified New Thebes site",
    ),
}

# district labels aligned with arcgis verified city (gps already valid)
district_fixes = {
    "CE00214": "Ihnasya Al Madinah",
    "CE00049": "Ihnasya",
    "CE00158": "Nasser",
    "CE01924": "El Idwa",
    "CE01925": "Abu Qurqas",
    "CE01926": "Abu Qurqas",
    "CE01927": "Samalut",
    "CE01990": "Sohag",
    "CE00089": "Al Usayrat",
    "CE01006": "Abu Tesht",
    "CE01950": "Naqada",
    "CE01951": "Luxor",
    "CE01952": "Luxor",
    "CE00021": "Esna",
    "CE00022": "Armant",
    "CE01773": "Al Tod",
    "CE00036": "Edfu",
    "CE00045": "Edfu",
    "CE00039": "Kom Ombo",
    "CE00040": "Abu Simbel",
    "CE00048": "Abu Simbel",
}

# verified regional nbts blood banks (law no 8 of 2021 + smc.gov.eg + arcgis/photon)
nbts_banks = [
    ("NBTS01", "Beni Suef Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم ببني سويف", "Beni Suef", "New Beni Suef", 29.0278079, 31.1089093, "+20137"),
    ("NBTS02", "Minya Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم بالمنيا", "Minya", "Minya", 28.0912566, 30.7640547, "+20862344061"),
    ("NBTS03", "Assiut Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم بأسيوط", "Assiut", "Assiut", 27.1774200, 31.1837220, "+20137"),
    ("NBTS04", "Sohag Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم بسوهاج", "Sohag", "Sohag", 26.5388832, 31.7069909, "+20932322585"),
    ("NBTS05", "Qena Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم بقنا", "Qena", "Qena", 26.1590900, 32.7072500, "+20137"),
    ("NBTS06", "Luxor Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم بالأقصر", "Luxor", "Luxor", 25.6871550, 32.6394680, "+20137"),
    ("NBTS07", "Aswan Regional Blood Transfusion Center (NBTS)", "المركز الإقليمي لنقل الدم بأسوان", "Aswan", "Aswan", 24.0576103, 32.8821440, "+20972304215"),
]

out_of_bounds_ids = {"CE00245", "CE00256", "CE00260", "CE00225", "CE00233", "CE00291", "CE00326"}


def read_csv(path):
    # read csv into list of dicts
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    # write list of dicts to csv
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def clean_html_noise(text):
    # strip stray xml tags and html entities from scraped names
    s = re.sub(r"</?g[^>]*>", "", str(text or ""))
    s = re.sub(r"&#\d+;", "", s)
    return s.strip()


def build_pure_api_dataset():
    # build strict zero-imputation dataset directly from raw commit 0530425
    raw_en = read_csv(os.path.join(raw_dir, "raw_facilities_en.csv"))
    raw_ar = read_csv(os.path.join(raw_dir, "raw_facilities_ar.csv"))
    cache = load_cache(os.path.join(out_dir, "api_cache.json"))

    ar_by_id = {r["canonical_entity_id"]: r["canonical_name"] for r in raw_ar}
    raw_by_id = {r["canonical_entity_id"]: r for r in raw_en}

    out_rows = []
    gov_fixes = 0
    coord_fixes = 0
    dist_fixes = 0

    for orig in raw_en:
        row = dict(orig)
        cid = row["canonical_entity_id"]
        notes = []

        # clean stray markup in 2 scraped names
        clean_name = clean_html_noise(row["canonical_name"])
        if clean_name != row["canonical_name"]:
            row["canonical_name"] = clean_name
            notes.append("cleaned_html_tag")

        lat = float(row["latitude_final"])
        lon = float(row["longitude_final"])

        # step 1: snap mohp centroid pins to matching scraped rooftop pins
        if cid in mohp_snaps and mohp_snaps[cid] in raw_by_id:
            tgt = raw_by_id[mohp_snaps[cid]]
            lat = float(tgt["latitude_final"])
            lon = float(tgt["longitude_final"])
            coord_fixes += 1
            notes.append(f"snapped_to_{mohp_snaps[cid]}")

        # step 2: apply api-verified city/swapped coordinate fixes
        if cid in api_coord_fixes:
            nlat, nlon, ndist, naddr, reason = api_coord_fixes[cid]
            lat, lon = nlat, nlon
            if ndist:
                row["district"] = ndist
            if naddr:
                row["address"] = naddr
            coord_fixes += 1
            notes.append(reason)

        row["latitude_final"] = f"{lat:.7f}".rstrip("0").rstrip(".")
        row["longitude_final"] = f"{lon:.7f}".rstrip("0").rstrip(".")

        # step 3: align governorate automatically from arcgis reverse geocode
        key = f"{lat:.6f},{lon:.6f}"
        ag = cache.get(key, {}).get("arcgis", {})
        bdc = cache.get(key, {}).get("bdc", {})
        ag_gov = norm_gov(ag.get("region", ""))
        ag_city = ag.get("city", "")
        ag_addr = ag.get("match_addr", "")
        bdc_loc = bdc.get("locality", "")

        # keep CE01370 in Sohag (border village confirmed by BigDataCloud)
        if cid != "CE01370" and cid not in out_of_bounds_ids and ag_gov in upper_egypt_govs:
            if row["governorate_assigned"] != ag_gov:
                notes.append(f"gov_{row['governorate_assigned']}_to_{ag_gov}")
                row["governorate_assigned"] = ag_gov
                gov_fixes += 1

        # step 4: align district label where gps is verified in true city
        if cid in district_fixes and row["district"] != district_fixes[cid]:
            row["district"] = district_fixes[cid]
            dist_fixes += 1
            notes.append(f"district_to_{district_fixes[cid]}")

        # append transparent api provenance columns (keep all raw blanks intact)
        row["original_arabic_name"] = ar_by_id.get(cid, "")
        row["arcgis_verified_gov"] = ag_gov
        row["arcgis_verified_city"] = ag_city
        row["arcgis_street_addr"] = ag_addr
        row["bdc_locality"] = bdc_loc
        row["routing_scope"] = (
            "OUT_OF_UPPER_EGYPT" if cid in out_of_bounds_ids
            else ("SUMMARY_ROW" if cid == "CE00130" else "UPPER_EGYPT")
        )
        row["audit_note"] = " | ".join(notes) if notes else "unchanged_raw_verified"
        row["google_maps_url"] = f"https://www.google.com/maps?q={lat},{lon}"
        out_rows.append(row)

    # sort north to south by governorate, district, name
    gov_rank = {g: i for i, g in enumerate(gov_order)}
    out_rows.sort(key=lambda r: (gov_rank.get(r["governorate_assigned"], 99), r["district"], r["canonical_name"]))

    out_path = os.path.join(out_dir, "pure_api_verified_facilities.csv")
    write_csv(out_path, out_rows, list(out_rows[0].keys()))
    print(f"wrote {len(out_rows)} rows to {out_path}")
    print(f"  coord_fixes={coord_fixes}, gov_fixes={gov_fixes}, district_fixes={dist_fixes}")

    # write regional nbts blood banks csv
    nbts_path = os.path.join(out_dir, "upper_egypt_regional_blood_banks.csv")
    nbts_rows = [
        {
            "id": x[0], "name": x[1], "arabic_name": x[2], "governorate": x[3],
            "district": x[4], "latitude": x[5], "longitude": x[6], "phone_e164": x[7],
            "google_maps_url": f"https://www.google.com/maps?q={x[5]},{x[6]}",
        }
        for x in nbts_banks
    ]
    write_csv(nbts_path, nbts_rows, list(nbts_rows[0].keys()))
    print(f"wrote {len(nbts_rows)} verified blood banks to {nbts_path}")

    return out_rows


def compare_to_project_master(repro_rows):
    # verify 100% coordinate, gov, district, and name match against project master csv
    if not os.path.exists(ref_master):
        print("reference master csv not found, skipping parity check")
        return

    ref_rows = read_csv(ref_master)
    ref_by_id = {r["canonical_entity_id"]: r for r in ref_rows}

    lat_diff, lon_diff, gov_diff, dist_diff, name_diff = 0, 0, 0, 0, 0
    diff_details = []

    for r in repro_rows:
        cid = r["canonical_entity_id"]
        ref = ref_by_id[cid]
        d_km = calc_km(
            float(r["latitude_final"]), float(r["longitude_final"]),
            float(ref["latitude_final"]), float(ref["longitude_final"]),
        )
        if d_km > 0.001:
            lat_diff += 1
            lon_diff += 1
            diff_details.append(f"  coord diff {cid}: repro=({r['latitude_final']},{r['longitude_final']}) ref=({ref['latitude_final']},{ref['longitude_final']}) d={d_km:.3f}km")
        if r["governorate_assigned"] != ref["governorate_assigned"]:
            gov_diff += 1
            diff_details.append(f"  gov diff {cid}: repro={r['governorate_assigned']} ref={ref['governorate_assigned']}")
        if r["district"] != ref["district"]:
            dist_diff += 1
            diff_details.append(f"  dist diff {cid}: repro={r['district']} ref={ref['district']}")
        if r["canonical_name"] != ref["canonical_name"]:
            name_diff += 1
            diff_details.append(f"  name diff {cid}: repro={r['canonical_name']} ref={ref['canonical_name']}")

    print("\nreproduction parity vs datasets/facilities_sorted_by_governorate.csv (N = 798):")
    print(f"  coordinate mismatches (>1m): {lat_diff}")
    print(f"  governorate mismatches:      {gov_diff}")
    print(f"  district mismatches:         {dist_diff}")
    print(f"  canonical_name mismatches:   {name_diff}")
    for line in diff_details[:20]:
        print(line)


if __name__ == "__main__":
    rows = build_pure_api_dataset()
    compare_to_project_master(rows)
