#!/usr/bin/env python3
# pure api and math coordinate verifier (zero ai, standard library only)

import argparse
import csv
import json
import math
import os
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

base_dir = os.path.dirname(os.path.abspath(__file__))
default_in = os.path.join(base_dir, "raw_inputs", "raw_facilities_en.csv")
default_out = os.path.join(base_dir, "outputs", "api_coord_report.csv")
default_cache = os.path.join(base_dir, "outputs", "api_cache.json")

# upper egypt district centers (lat, lon, gov)
districts = {
    "Al Wasta": (29.3360, 31.2060, "Beni Suef"),
    "Nasser": (29.1415, 31.1260, "Beni Suef"),
    "Beni Suef": (29.0661, 31.0994, "Beni Suef"),
    "Ihnasya": (29.0865, 30.9355, "Beni Suef"),
    "Biba": (28.9205, 30.9850, "Beni Suef"),
    "Sumusta": (28.9185, 30.8540, "Beni Suef"),
    "Al Fashn": (28.8235, 30.8995, "Beni Suef"),
    "El Idwa": (28.6980, 30.7580, "Minya"),
    "Maghagha": (28.6485, 30.8425, "Minya"),
    "Beni Mazar": (28.4960, 30.8025, "Minya"),
    "Matai": (28.4190, 30.7790, "Minya"),
    "Samalut": (28.3120, 30.7105, "Minya"),
    "Minya": (28.0980, 30.7520, "Minya"),
    "Abu Qurqas": (27.9310, 30.8380, "Minya"),
    "Mallawi": (27.7315, 30.8415, "Minya"),
    "Deir Mawas": (27.6415, 30.8485, "Minya"),
    "Dairut": (27.5560, 30.8075, "Assiut"),
    "Al Qusiya": (27.4415, 30.8180, "Assiut"),
    "Manfalut": (27.3105, 30.9700, "Assiut"),
    "Assiut": (27.1810, 31.1837, "Assiut"),
    "Abnoub": (27.2695, 31.1510, "Assiut"),
    "Al Fath": (27.1950, 31.2200, "Assiut"),
    "Sahel Selim": (27.0580, 31.3250, "Assiut"),
    "Al Badari": (26.9920, 31.4150, "Assiut"),
    "Abu Tig": (27.0435, 31.3185, "Assiut"),
    "Sedfa": (26.9475, 31.3675, "Assiut"),
    "Al Ghanayem": (26.8630, 31.3370, "Assiut"),
    "Tima": (26.9095, 31.4345, "Sohag"),
    "Tahta": (26.7690, 31.5020, "Sohag"),
    "Juhayna": (26.6730, 31.4980, "Sohag"),
    "Al Maragha": (26.6980, 31.6020, "Sohag"),
    "Saqalta": (26.6550, 31.6675, "Sohag"),
    "Akhmim": (26.5640, 31.7450, "Sohag"),
    "Sohag": (26.5569, 31.6948, "Sohag"),
    "Al Monshaah": (26.4765, 31.8030, "Sohag"),
    "Al Usayrat": (26.3950, 31.8250, "Sohag"),
    "Girga": (26.3385, 31.8915, "Sohag"),
    "Al Balyana": (26.2355, 32.0040, "Sohag"),
    "Dar El Salam": (26.2650, 32.0500, "Sohag"),
    "Abu Tesht": (26.1155, 32.1180, "Qena"),
    "Farshut": (26.0550, 32.1645, "Qena"),
    "Nag Hammadi": (26.0490, 32.2410, "Qena"),
    "Al Waqf": (26.0846, 32.4240, "Qena"),
    "Dishna": (26.1245, 32.4730, "Qena"),
    "Qena": (26.1615, 32.7180, "Qena"),
    "Qift": (25.9985, 32.8155, "Qena"),
    "Qus": (25.9145, 32.7635, "Qena"),
    "Naqada": (25.9015, 32.7245, "Qena"),
    "New Tiba": (25.7395, 32.7620, "Luxor"),
    "Al Ziniya": (25.7470, 32.6830, "Luxor"),
    "Luxor": (25.6872, 32.6396, "Luxor"),
    "Al Bayadiya": (25.6540, 32.6415, "Luxor"),
    "Al Qurna": (25.7285, 32.6100, "Luxor"),
    "Al Tod": (25.5810, 32.5360, "Luxor"),
    "Armant": (25.6225, 32.5315, "Luxor"),
    "Esna": (25.2935, 32.5540, "Luxor"),
    "Al Sibaiya": (25.1748, 32.6786, "Aswan"),
    "Edfu": (24.9785, 32.8735, "Aswan"),
    "Kom Ombo": (24.4760, 32.9460, "Aswan"),
    "Nasr Al-Nuba": (24.5320, 32.9890, "Aswan"),
    "Daraw": (24.4050, 32.9225, "Aswan"),
    "Aswan": (24.0889, 32.8998, "Aswan"),
    "Abu Simbel": (22.3490, 31.6160, "Aswan"),
}

# normalize arcgis governorate names to english
gov_map = {
    "بنى سويف": "Beni Suef", "بني سويف": "Beni Suef", "Bani Suwayf": "Beni Suef", "Beni Suef": "Beni Suef",
    "المنية": "Minya", "المنيا": "Minya", "El Menia": "Minya", "Al Minya": "Minya", "Minya": "Minya",
    "أسيوط": "Assiut", "اسيوط": "Assiut", "Assiout": "Assiut", "Asyut": "Assiut", "Assiut": "Assiut",
    "سوهاج": "Sohag", "Souhaj": "Sohag", "Sohag": "Sohag",
    "قنا": "Qena", "Qina": "Qena", "Qinā": "Qena", "Qena": "Qena",
    "الأقصر": "Luxor", "الاقصر": "Luxor", "al-'Uqsur": "Luxor", "Al Uqsur": "Luxor", "Luxor": "Luxor",
    "أسوان": "Aswan", "اسوان": "Aswan", "Aswan": "Aswan",
    "الجيزة": "Giza", "الجيزه": "Giza", "Al Jizah": "Giza", "Giza": "Giza",
    "مطروح": "Marsa Matrouh", "Matruh": "Marsa Matrouh", "Marsa Matrouh": "Marsa Matrouh",
}

upper_egypt_govs = {"Beni Suef", "Minya", "Assiut", "Sohag", "Qena", "Luxor", "Aswan"}

olc_chars = "23456789CFGHJMPQRVWX"
olc_idx = {ch: i for i, ch in enumerate(olc_chars)}
plus_code_re = re.compile(r"\b([23456789CFGHJMPQRVWX]{4,8}\+[23456789CFGHJMPQRVWX]{2,3})\b", re.I)


def calc_km(lat1, lon1, lat2, lon2):
    # haversine distance in kilometers
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def decode_full_olc(code):
    # decode full plus code to center lat, lon
    code = code.upper().replace("+", "")
    lat, lon = -90.0, -180.0
    lat_res, lon_res = 400.0, 400.0
    pairs = min(len(code), 10)
    for i in range(0, pairs, 2):
        lat_res /= 20.0
        lon_res /= 20.0
        lat += olc_idx[code[i]] * lat_res
        lon += olc_idx[code[i + 1]] * lon_res
    if len(code) > 10:
        for ch in code[10:]:
            lat_res /= 5.0
            lon_res /= 4.0
            val = olc_idx[ch]
            lat += (val // 4) * lat_res
            lon += (val % 4) * lon_res
    return lat + lat_res / 2.0, lon + lon_res / 2.0


def encode_olc_prefix(lat, lon):
    # encode 4-char prefix for a 1-degree grid cell
    lat = min(max(lat + 90.0, 0.0), 179.999999)
    lon = min(max(lon + 180.0, 0.0), 359.999999)
    return (
        olc_chars[int(lat // 20)]
        + olc_chars[int(lon // 20)]
        + olc_chars[int(lat % 20)]
        + olc_chars[int(lon % 20)]
    )


def decode_plus_code(short_code, ref_lat, ref_lon):
    # recover lat, lon from short plus code near reference point
    short_code = short_code.upper().strip()
    if "+" not in short_code:
        return None
    before = short_code.split("+")[0]
    if len(before) == 8:
        return decode_full_olc(short_code)
    if len(before) != 4:
        return None

    best_pt, best_km = None, 1e9
    for dlat in (-1, 0, 1):
        for dlon in (-1, 0, 1):
            full = encode_olc_prefix(ref_lat + dlat, ref_lon + dlon) + short_code
            try:
                clat, clon = decode_full_olc(full)
                dist = calc_km(ref_lat, ref_lon, clat, clon)
                if dist < best_km:
                    best_km = dist
                    best_pt = (clat, clon)
            except Exception:
                continue
    return best_pt


def find_nearest_district(lat, lon):
    # find closest known district center
    best_name, best_gov, best_km = "", "", 1e9
    for name, (dlat, dlon, gov) in districts.items():
        d = calc_km(lat, lon, dlat, dlon)
        if d < best_km:
            best_name, best_gov, best_km = name, gov, d
    return best_name, best_gov, best_km


def fetch_json(url, timeout=15):
    # fetch json from public rest api
    req = urllib.request.Request(url, headers={"User-Agent": "MaternaCareVerifier/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def reverse_arcgis(lat, lon):
    # query esri arcgis world geocodeserver reverse endpoint
    url = (
        "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/"
        f"reverseGeocode?f=json&langCode=ar&location={lon},{lat}"
    )
    for attempt in range(3):
        try:
            data = fetch_json(url)
            addr = data.get("address", {})
            return {
                "ok": True,
                "region": addr.get("Region", ""),
                "city": addr.get("City", ""),
                "match_addr": addr.get("Match_addr", ""),
            }
        except Exception as exc:
            if attempt == 2:
                return {"ok": False, "error": str(exc)}
            time.sleep(0.5 * (attempt + 1))


def reverse_bdc(lat, lon):
    # query bigdatacloud free reverse geocode endpoint
    url = (
        "https://api.bigdatacloud.net/data/reverse-geocode-client"
        f"?latitude={lat}&longitude={lon}&localityLanguage=en"
    )
    try:
        data = fetch_json(url, timeout=12)
        return {
            "ok": True,
            "subdiv": data.get("principalSubdivision", ""),
            "locality": data.get("locality", "") or data.get("city", ""),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def pick_col(headers, patterns):
    # find first matching column name from regex list
    for pat in patterns:
        for h in headers:
            if re.search(pat, h, re.I):
                return h
    return None


def norm_gov(raw_gov):
    # map arabic or variant governorate name to standard english
    s = str(raw_gov or "").strip()
    if s in gov_map:
        return gov_map[s]
    for k, v in gov_map.items():
        if k in s:
            return v
    return s


def load_cache(cache_path):
    # load existing api cache if present
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    # reuse existing grad2 cache if available to avoid redundant api calls
    grad_cache = "/home/yousefmahmoudali/Desktop/GradII/Q&A/cache_reverse_geocode_798.json"
    if os.path.exists(grad_cache):
        with open(grad_cache, "r", encoding="utf-8") as f:
            old = json.load(f)
        converted = {}
        for k, v in old.items():
            ag = v.get("arcgis", {})
            bdc = v.get("bdc", {})
            converted[k] = {
                "arcgis": {
                    "ok": ag.get("ok", False),
                    "region": ag.get("region", ""),
                    "city": ag.get("city", ""),
                    "match_addr": ag.get("match_addr", ""),
                },
                "bdc": {
                    "ok": bdc.get("ok", False),
                    "subdiv": bdc.get("principalSubdivision", ""),
                    "locality": bdc.get("locality", "") or bdc.get("city", ""),
                },
            }
        return converted
    return {}


def verify_csv(input_path, output_path, cache_path, max_workers=10):
    # verify every coordinate in input csv using math + live rest apis
    with open(input_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        rows = list(reader)

    id_col = pick_col(headers, [r"^canonical_entity_id$", r"id"])
    name_col = pick_col(headers, [r"^canonical_name$", r"name"])
    gov_col = pick_col(headers, [r"^governorate", r"gov"])
    dist_col = pick_col(headers, [r"^district$", r"city", r"markaz"])
    addr_col = pick_col(headers, [r"^address$", r"addr"])
    lat_col = pick_col(headers, [r"^latitude_final$", r"^lat"])
    lon_col = pick_col(headers, [r"^longitude_final$", r"^lon", r"^lng"])

    if not lat_col or not lon_col:
        raise ValueError(f"missing lat/lon columns in {input_path}")

    # count duplicate coordinates to catch centroid fallback dumps
    coord_freq = {}
    parsed_coords = []
    for row in rows:
        try:
            lat = float(row[lat_col])
            lon = float(row[lon_col])
            key = f"{lat:.6f},{lon:.6f}"
            coord_freq[key] = coord_freq.get(key, 0) + 1
            parsed_coords.append((lat, lon, key))
        except Exception:
            parsed_coords.append((None, None, ""))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    cache = load_cache(cache_path)

    # query uncached coordinates in parallel
    to_fetch = {}
    for lat, lon, key in parsed_coords:
        if key and (key not in cache or not cache[key].get("arcgis", {}).get("ok")):
            to_fetch[key] = (lat, lon)

    if to_fetch:
        print(f"querying arcgis + bigdatacloud for {len(to_fetch)} unique coordinates...")
        done = 0
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {
                pool.submit(lambda p: (reverse_arcgis(p[0], p[1]), reverse_bdc(p[0], p[1])), pt): k
                for k, pt in to_fetch.items()
            }
            for fut in as_completed(futs):
                k = futs[fut]
                ag, bdc = fut.result()
                cache[k] = {"arcgis": ag, "bdc": bdc}
                done += 1
                if done % 100 == 0 or done == len(to_fetch):
                    print(f"  fetched {done}/{len(to_fetch)}")

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

    out_rows = []
    counts = {}
    for idx, row in enumerate(rows):
        lat, lon, key = parsed_coords[idx]
        cid = row.get(id_col, f"ROW_{idx + 1}") if id_col else f"ROW_{idx + 1}"
        name = row.get(name_col, "") if name_col else ""
        gov = row.get(gov_col, "") if gov_col else ""
        dist = row.get(dist_col, "") if dist_col else ""
        addr = row.get(addr_col, "") if addr_col else ""

        if lat is None or lon is None:
            status = "MISSING_COORD"
            out_rows.append({
                "id": cid, "name": name, "assigned_gov": gov, "assigned_district": dist,
                "lat": "", "lon": "", "same_coord_count": 0, "nearest_district": "",
                "nearest_km": "", "plus_code_delta_km": "", "arcgis_gov": "",
                "arcgis_city": "", "arcgis_addr": "", "bdc_locality": "",
                "status": status, "google_maps_url": "",
            })
            counts[status] = counts.get(status, 0) + 1
            continue

        same_cnt = coord_freq.get(key, 1)
        near_dist, near_gov, near_km = find_nearest_district(lat, lon)
        ag = cache.get(key, {}).get("arcgis", {})
        bdc = cache.get(key, {}).get("bdc", {})

        ag_gov = norm_gov(ag.get("region", ""))
        ag_city = ag.get("city", "")
        ag_addr = ag.get("match_addr", "")
        bdc_loc = bdc.get("locality", "")

        # check plus code match and swapped lat/lon
        plus_delta = ""
        swapped = False
        m_olc = plus_code_re.search(addr)
        if m_olc:
            code = m_olc.group(1)
            pt = decode_plus_code(code, lat, lon)
            if pt:
                d_norm = calc_km(lat, lon, pt[0], pt[1])
                plus_delta = f"{d_norm:.3f}"
                pt_swap = decode_plus_code(code, lon, lat)
                if pt_swap and calc_km(lon, lat, pt_swap[0], pt_swap[1]) < 0.5 and d_norm > 1.0:
                    swapped = True

        # classify row status purely from math + api responses
        flags = []
        if swapped:
            flags.append("SWAPPED_LAT_LON")
        if same_cnt >= 3:
            flags.append("CENTROID_CLUSTER")
        if ag_gov and ag_gov not in upper_egypt_govs:
            flags.append("OUT_OF_UPPER_EGYPT")
        elif gov and ag_gov and ag_gov != gov:
            flags.append("WRONG_GOV")
        if plus_delta and float(plus_delta) > 1.0 and not swapped:
            flags.append("PLUS_CODE_MISMATCH")

        status = " | ".join(flags) if flags else "VERIFIED_OK"
        counts[status] = counts.get(status, 0) + 1

        out_rows.append({
            "id": cid,
            "name": name,
            "assigned_gov": gov,
            "assigned_district": dist,
            "lat": lat,
            "lon": lon,
            "same_coord_count": same_cnt,
            "nearest_district": near_dist,
            "nearest_km": round(near_km, 2),
            "plus_code_delta_km": plus_delta,
            "arcgis_gov": ag_gov,
            "arcgis_city": ag_city,
            "arcgis_addr": ag_addr,
            "bdc_locality": bdc_loc,
            "status": status,
            "google_maps_url": f"https://www.google.com/maps?q={lat},{lon}",
        })

    fieldnames = list(out_rows[0].keys())
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"wrote {len(out_rows)} verified rows to {output_path}")
    print("status summary:")
    for k, v in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="pure api coordinate verifier")
    parser.add_argument("--input", default=default_in, help="path to input csv")
    parser.add_argument("--output", default=default_out, help="path to report csv")
    parser.add_argument("--cache", default=default_cache, help="path to api cache json")
    args = parser.parse_args()
    verify_csv(args.input, args.output, args.cache)
