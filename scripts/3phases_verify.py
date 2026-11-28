#!/usr/bin/env python3
# three-tier multi-source consensus and reverse-lookup verification (zero ai, stdlib only)

import csv
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

base_dir = os.path.dirname(os.path.abspath(__file__))
raw_sources_dir = os.path.join(base_dir, "raw_sources")
out_dir = os.path.join(base_dir, "outputs")

main_csv_path = "/home/yousefmahmoudali/Desktop/GradII/datasets/facilities_sorted_by_governorate.csv"
validation_csv_path = "/home/yousefmahmoudali/Desktop/GradII/Q&A/hospital_validation.csv"
arcgis_cache_path = os.path.join(out_dir, "api_cache.json")
arcgis_poi_cache_path = os.path.join(out_dir, "arcgis_poi_cache.json")
osm_overpass_cache_path = os.path.join(out_dir, "osm_upper_egypt_medical_pois.json")
photon_cache_path = os.path.join(out_dir, "photon_reverse_cache.json")

full_report_path = os.path.join(out_dir, "3Phases_verification_full.csv")
manual_queue_path = os.path.join(out_dir, "manual_review_queue.csv")
summary_md_path = os.path.join(out_dir, "leader_3tier_summary.md")

olc_chars = "23456789CFGHJMPQRVWX"
olc_idx = {ch: i for i, ch in enumerate(olc_chars)}
plus_code_re = re.compile(r"\b([23456789CFGHJMPQRVWX]{4,8}\+[23456789CFGHJMPQRVWX]{2,3})\b", re.I)

upper_egypt_govs = {"Beni Suef", "Minya", "Assiut", "Sohag", "Qena", "Luxor", "Aswan"}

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

# stopwords excluded from distinctive name overlap
stopwords = {
    "hospital", "hospitals", "clinic", "clinics", "center", "centre", "medical",
    "health", "unit", "private", "public", "care", "doctor", "doctors", "dr",
    "prof", "al", "el", "the", "of", "for", "and", "in", "at", "new", "city",
    "markaz", "qism", "st", "street", "road", "egypt", "upper", "governorate",
    "specialized", "specialised", "specialist", "integrated", "rural", "family",
    "مستشفي", "مستشفيات", "عياده", "عيادات", "مركز", "مراكز", "وحده", "وحدات",
    "طبي", "طبيه", "صحه", "صحي", "صحيه", "تخصصي", "تخصصيه", "خاص", "خاصه",
    "دكتور", "دكتوره", "استاذ", "في", "من", "علي", "الي", "عن", "شارع",
    "مدينه", "قريه", "محافظه", "مصر", "الطبي", "الطبيه", "التخصصي", "التخصصيه",
    "متكامل", "تكامل", "اسره", "رعايه", "قسم", "طريق", "بن", "ابو", "ام",
}

# facility type tags used as tie-breakers with place names
type_groups = {
    "general": {"general", "عام", "عامه", "عمومي"},
    "central": {"central", "مركزي", "مركزيه"},
    "university": {"university", "جامعي", "جامعه", "جامعيه", "كليه"},
    "teaching": {"teaching", "تعليمي", "تعليميه"},
    "insurance": {"insurance", "تامين", "شامل", "هيئه"},
    "maternity": {"maternity", "women", "obstetrics", "gynecology", "birth", "نساء", "توليد", "ولاده", "مراه", "امومه"},
    "pediatric": {"pediatric", "children", "kids", "اطفال", "طفوله"},
    "eye": {"eye", "ophthalmology", "ophthalmic", "رمد", "عيون"},
    "fever": {"fever", "حميات"},
    "chest": {"chest", "صدر", "صدريه"},
    "mental": {"mental", "psychiatric", "نفسيه", "عصبيه"},
    "oncology": {"oncology", "cancer", "اورام"},
    "heart": {"heart", "cardiac", "cardiology", "قلب", "قسطره"},
    "military": {"military", "armed", "عسكري", "عسكريه", "قوات", "مسلحه"},
    "police": {"police", "شرطه"},
    "mabarra": {"mabarra", "mabara", "مبره"},
    "evangelical": {"evangelical", "انجيلي", "انجيليه"},
}

# common arabic-to-english place and hospital root pairs
cross_lang_map = {
    "بني": "beni", "سويف": "suef", "فشن": "fashn", "ببا": "biba", "واسطي": "wasta",
    "ناصر": "nasser", "اهناسيا": "ihnasya", "اهانسيا": "ihnasya", "سمسطا": "sumusta",
    "منيا": "minya", "عدوه": "idwa", "مغاغه": "maghagha", "مزار": "mazar",
    "مطاي": "matai", "سمالوط": "samalut", "قرقاص": "qurqas", "ملوي": "mallawi",
    "مواس": "mawas", "ديروط": "dairut", "قوصيه": "qusiya", "منفلوط": "manfalut",
    "اسيوط": "assiut", "ابنوب": "abnoub", "فتح": "fath", "سليم": "selim",
    "بداري": "badari", "تيج": "tig", "صدفا": "sedfa", "غنايم": "ghanayem",
    "طما": "tima", "طهطا": "tahta", "جهينه": "juhayna", "مراغه": "maragha",
    "ساقلته": "saqalta", "اخميم": "akhmim", "سوهاج": "sohag", "منشاه": "monshaah",
    "عسيرات": "usayrat", "جرجا": "girga", "بلينا": "balyana", "سلام": "salam",
    "تشت": "tesht", "فرشوط": "farshut", "حمادي": "hammadi", "وقف": "waqf",
    "دشنا": "dishna", "قنا": "qena", "قفط": "qift", "قوص": "qus", "نقاده": "naqada",
    "طيبه": "tiba", "زينيه": "ziniya", "اقصر": "luxor", "بياضيه": "bayadiya",
    "قرنه": "qurna", "طود": "tod", "ارمنت": "armant", "اسنا": "esna",
    "سباعيه": "sibaiya", "ادفو": "edfu", "امبو": "ombo", "نوبه": "nuba",
    "دراو": "daraw", "اسوان": "aswan", "سمبل": "simbel", "فيوم": "fayoum",
    "شفاء": "shifa", "رحمه": "rahma", "امل": "amal", "حياه": "hayat",
    "نيل": "nile", "نور": "nour", "زهراء": "zahraa", "ايمان": "iman",
    "فؤاد": "fouad", "هلال": "hilal", "صفوه": "safwa", "اندلس": "andalus",
    "رساله": "resala", "احمد": "ahmed", "محمد": "mohamed", "علي": "ali",
    "حسن": "hassan", "حسين": "hussein", "محمود": "mahmoud", "ابراهيم": "ibrahim",
    "خالد": "khaled", "طارق": "tarek", "عمر": "omar", "مصطفي": "mostafa",
    "يوسف": "youssef", "سعيد": "saeed", "شروق": "shorouk", "خيري": "charity",
    "دولي": "international", "ملك": "malak", "روفان": "rovan", "كرنك": "karnak",
    "ايزيس": "isis", "مسله": "masalla", "جامعي": "university", "عام": "general",
    "مركزي": "central", "تعليمي": "teaching", "تامين": "insurance", "مبره": "mabarra",
    "رمد": "eye", "حميات": "fever", "صدر": "chest", "اورام": "oncology",
    "قلب": "heart", "اطفال": "pediatric", "نساء": "maternity", "توليد": "maternity",
    "عسكري": "military", "شرطه": "police", "انجيلي": "evangelical",
    "مبارك": "mubarak", "وادي": "valley", "جنوب": "south", "دار": "dar",
}

gov_place_tokens = {
    "beni", "suef", "minya", "assiut", "sohag", "qena", "luxor", "aswan",
    "بني", "سويف", "منيا", "اسيوط", "سوهاج", "قنا", "اقصر", "اسوان",
}

# medical keywords to detect medical pois in reverse lookup responses
medical_poi_keywords = (
    "hospital", "clinic", "medical", "maternity", "infirmary", "dispensary",
    "health", "doctor", "sanatorium", "polyclinic", "emergency",
    "مستشفى", "مستشفي", "عيادة", "عياده", "عيادات", "مركز طبي", "وحدة صحية",
    "وحده صحيه", "رعاية صحية", "مستوصف", "مبرة", "مبره", "رمد", "حميات",
    "توليد", "نساء", "الطب", "طبي", "صحي", "صحية", "طبية", "التأمين الصحي",
    "دكتور", "دكتورة", "معمل", "اشعة", "أشعة", "صيدلية", "صيدليه",
)

osm_medical_values = {
    "hospital", "clinic", "doctors", "dentist", "pharmacy", "healthcare",
    "nursing_home", "birthing_centre", "centre", "laboratory", "optometrist",
}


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


def norm_gov(raw_gov):
    # normalize arabic or variant governorate name to english
    s = str(raw_gov or "").strip()
    if s in gov_map:
        return gov_map[s]
    for k, v in gov_map.items():
        if k in s:
            return v
    return s


def norm_arabic(text):
    # normalize arabic characters and strip diacritics
    s = str(text or "")
    s = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    return s


def tokenize(text):
    # extract normalized arabic and english tokens plus cross-script aliases
    s = norm_arabic(text).lower()
    raw_tokens = re.findall(r"[\u0621-\u064a]+|[a-z0-9]+", s)
    out = set()
    for tok in raw_tokens:
        if len(tok) < 2:
            continue
        # strip common arabic prefixes
        if re.match(r"^[\u0621-\u064a]+$", tok):
            clean = tok
            for pref in ("بال", "وال", "كال", "فال", "لل", "ال"):
                if clean.startswith(pref) and len(clean) - len(pref) >= 3:
                    clean = clean[len(pref):]
                    break
            out.add(clean)
            if clean in cross_lang_map:
                out.add(cross_lang_map[clean])
        else:
            # normalize common english spelling variants
            clean = tok
            if clean.startswith("el") and len(clean) >= 6:
                out.add(clean[2:])
            if clean.startswith("al") and len(clean) >= 6:
                out.add(clean[2:])
            out.add(clean)
    return out


def extract_type_tags(tokens):
    # return canonical facility type tags present in token set
    found = set()
    for tag, words in type_groups.items():
        if tokens & words:
            found.add(tag)
    return found


def names_match(name_a, name_b):
    # check if two facility names refer to the same facility
    toks_a = tokenize(name_a)
    toks_b = tokenize(name_b)
    if not toks_a or not toks_b:
        return False

    # remove generic stopwords
    core_a = {t for t in toks_a if t not in stopwords and len(t) >= 3}
    core_b = {t for t in toks_b if t not in stopwords and len(t) >= 3}
    shared = core_a & core_b

    # allow prefix match for spelling variants like benisuef vs beni suef or fayoumy vs fayoumi
    if not shared:
        for a in core_a:
            if len(a) < 5:
                continue
            for b in core_b:
                if len(b) < 5:
                    continue
                if a[:5] == b[:5] or a in b or b in a:
                    shared.add(a)

    if not shared:
        return False

    # check if shared tokens include any non-governorate distinctive word
    distinctive_shared = shared - gov_place_tokens
    if distinctive_shared:
        # reject only if both names declare explicit conflicting specialties
        types_a = extract_type_tags(toks_a)
        types_b = extract_type_tags(toks_b)
        exclusive_specs = {"eye", "fever", "chest", "mental", "oncology", "heart"}
        if (types_a & exclusive_specs) and (types_b & exclusive_specs):
            if not (types_a & types_b):
                return False
        return True

    # if only governorate name overlaps, require matching facility type tag
    types_a = extract_type_tags(toks_a)
    types_b = extract_type_tags(toks_b)
    if types_a and types_b and (types_a & types_b):
        return True
    return False


def is_medical_text(text):
    # return true if text contains any arabic or english medical facility keyword
    s = norm_arabic(text).lower()
    for kw in medical_poi_keywords:
        if norm_arabic(kw).lower() in s:
            return True
    return False


def parse_float(val):
    # safely parse float or return none
    try:
        s = str(val or "").strip()
        if not s:
            return None
        return float(s)
    except Exception:
        return None


def load_raw_sources():
    # load all 8 untouched raw source files from raw_sources folder
    source_specs = [
        ("google_maps_scrape", "upper_egypt_hospitals_scraped.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
        ("osm_healthsites", "egypt.csv", "Y", "X", "name", "operator", "amenity"),
        ("mohp_registry", "mohp_upper_egypt_hospitals.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
        ("uhia_registry", "uhia_upper_egypt_hospitals.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
        ("smc_registry", "smc_hospitals_target_govs.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
        ("minya_registry", "minya_hospitals.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
        ("qena_registry", "qena_hospitals.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
        ("university_registry", "university_hospitals_with_provenance_beni_suef_qena_luxor_aswan_fayoum.csv", "latitude", "longitude", "hospital_name", "normalized_name", "alternate_names"),
    ]

    records = []
    stats = {}
    for src_tag, fname, lat_c, lon_c, name_c1, name_c2, name_c3 in source_specs:
        fpath = os.path.join(raw_sources_dir, fname)
        if not os.path.exists(fpath):
            print(f"warning: missing raw source file {fpath}")
            continue
        kept = 0
        skipped_centroid = 0
        with open(fpath, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                lat = parse_float(row.get(lat_c))
                lon = parse_float(row.get(lon_c))
                if lat is None or lon is None:
                    continue
                # skip fake city-center centroids so they never count as exact coords
                c_status = str(row.get("coordinate_status", "")).strip().lower()
                c_unc = parse_float(row.get("coord_uncertainty_km"))
                if "approx_city_centre" in c_status or "imputed" in c_status:
                    skipped_centroid += 1
                    continue
                if c_unc is not None and c_unc > 2.0:
                    skipped_centroid += 1
                    continue
                # filter to upper egypt + buffer bounding box for speed
                if not (21.5 <= lat <= 31.5 and 24.0 <= lon <= 35.0):
                    continue
                full_name = " ".join(
                    str(row.get(c, "")).strip()
                    for c in (name_c1, name_c2, name_c3)
                    if str(row.get(c, "")).strip()
                )
                primary_name = str(row.get(name_c1, "")).strip() or full_name
                records.append({
                    "source": src_tag,
                    "lat": lat,
                    "lon": lon,
                    "name": primary_name,
                    "full_name": full_name,
                })
                kept += 1
        stats[src_tag] = (kept, skipped_centroid)
    return records, stats


def build_spatial_grid(records, cell_deg=0.01):
    # index points into ~1.1km grid buckets for fast spatial lookup
    grid = {}
    for rec in records:
        gx = int(math.floor(rec["lat"] / cell_deg))
        gy = int(math.floor(rec["lon"] / cell_deg))
        grid.setdefault((gx, gy), []).append(rec)
    return grid


def query_grid(grid, lat, lon, cell_deg=0.01):
    # return all records in the 3x3 grid neighborhood around lat, lon
    gx = int(math.floor(lat / cell_deg))
    gy = int(math.floor(lon / cell_deg))
    out = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            out.extend(grid.get((gx + dx, gy + dy), ()))
    return out


def fetch_osm_overpass_pois():
    # fetch all mapped osm medical pois across upper egypt in one fast api call
    if os.path.exists(osm_overpass_cache_path):
        with open(osm_overpass_cache_path, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached:
            print(f"reusing {len(cached)} cached osm overpass medical pois")
            return cached

    query = """
    [out:json][timeout:45];
    (
      node["amenity"~"^(hospital|clinic|doctors|pharmacy)$"](22.0,29.0,29.6,33.5);
      way["amenity"~"^(hospital|clinic|doctors|pharmacy)$"](22.0,29.0,29.6,33.5);
      relation["amenity"~"^(hospital|clinic|doctors|pharmacy)$"](22.0,29.0,29.6,33.5);
      node["healthcare"](22.0,29.0,29.6,33.5);
      way["healthcare"](22.0,29.0,29.6,33.5);
      relation["healthcare"](22.0,29.0,29.6,33.5);
    );
    out center tags;
    """
    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter",
    ]
    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")

    for ep in endpoints:
        try:
            print(f"querying live osm overpass api ({ep})...")
            req = urllib.request.Request(
                ep,
                data=payload,
                headers={"User-Agent": "MaternaCareVerifier/1.0"},
            )
            with urllib.request.urlopen(req, timeout=50) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            pois = []
            for el in data.get("elements", []):
                tags = el.get("tags", {})
                lat = el.get("lat")
                lon = el.get("lon")
                if lat is None or lon is None:
                    center = el.get("center", {})
                    lat = center.get("lat")
                    lon = center.get("lon")
                if lat is None or lon is None:
                    continue
                name_parts = [
                    tags.get("name", ""),
                    tags.get("name:ar", ""),
                    tags.get("name:en", ""),
                    tags.get("alt_name", ""),
                    tags.get("operator", ""),
                ]
                primary_name = tags.get("name", "") or tags.get("name:ar", "") or tags.get("name:en", "")
                full_name = " ".join(p.strip() for p in name_parts if p and p.strip())
                if not full_name:
                    continue
                pois.append({
                    "lat": float(lat),
                    "lon": float(lon),
                    "name": primary_name or full_name,
                    "full_name": full_name,
                    "amenity": tags.get("amenity", "") or tags.get("healthcare", ""),
                })
            save_json(osm_overpass_cache_path, pois)
            print(f"fetched and cached {len(pois)} live osm medical pois across upper egypt")
            return pois
        except Exception as exc:
            print(f"overpass mirror failed ({ep}): {exc}")

    print("warning: overpass api unreachable, continuing with cached photon + arcgis")
    return []


def fetch_arcgis_poi(lat, lon):
    # query arcgis reverse geocode specifically for nearest point of interest
    url = (
        "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/"
        f"reverseGeocode?f=json&langCode=ar&featureTypes=POI&location={lon},{lat}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "MaternaCareVerifier/1.0"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            addr = data.get("address", {})
            loc = data.get("location", {})
            dist_m = 9999.0
            if "y" in loc and "x" in loc:
                dist_m = round(calc_km(lat, lon, float(loc["y"]), float(loc["x"])) * 1000.0, 1)
            return {
                "ok": True,
                "name": addr.get("PlaceName", "") or addr.get("Match_addr", ""),
                "match_addr": addr.get("Match_addr", ""),
                "type": addr.get("Type", ""),
                "dist_m": dist_m,
            }
        except Exception as exc:
            if attempt == 1:
                return {"ok": False, "error": str(exc), "name": "", "dist_m": 9999.0}
            time.sleep(0.3)


def load_json_safe(path):
    # load json file if it exists else return empty dict
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_json(path, obj):
    # write json file with utf-8 encoding
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def run_verification():
    # execute the three-tier verification workflow on the main dataset
    os.makedirs(out_dir, exist_ok=True)

    # load main dataset and arabic names from validation table
    with open(main_csv_path, "r", encoding="utf-8-sig", newline="") as f:
        main_reader = csv.DictReader(f)
        main_headers = list(main_reader.fieldnames or [])
        main_rows = list(main_reader)

    ar_name_by_id = {}
    if os.path.exists(validation_csv_path):
        with open(validation_csv_path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                ar_name_by_id[r["canonical_entity_id"]] = r.get("original_arabic_name", "").strip()

    print(f"loaded {len(main_rows)} facilities from {main_csv_path}")

    # load all 8 raw sources and build spatial index
    raw_records, raw_stats = load_raw_sources()
    grid = build_spatial_grid(raw_records)
    print("raw source records loaded (exact_coords_kept, centroids_excluded):")
    for k, (kept, skipped) in raw_stats.items():
        print(f"  {k}: kept={kept}, centroids_excluded={skipped}")

    # load live osm overpass medical pois in one fast batch query
    osm_pois = fetch_osm_overpass_pois()
    osm_grid = build_spatial_grid(osm_pois)

    # load existing arcgis address cache and partial photon cache
    arcgis_cache = load_json_safe(arcgis_cache_path)
    photon_cache = load_json_safe(photon_cache_path)
    arcgis_poi_cache = load_json_safe(arcgis_poi_cache_path)

    # query arcgis poi reverse lookup for unique coordinates (fast, parallel)
    unique_coords = {}
    for row in main_rows:
        lat = parse_float(row.get("latitude_final"))
        lon = parse_float(row.get("longitude_final"))
        if lat is not None and lon is not None:
            unique_coords[f"{lat:.6f},{lon:.6f}"] = (lat, lon)

    missing_poi = {k: pt for k, pt in unique_coords.items() if k not in arcgis_poi_cache}
    if missing_poi:
        print(f"querying arcgis poi reverse api for {len(missing_poi)} unique coordinates...")
        done = 0
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = {pool.submit(fetch_arcgis_poi, pt[0], pt[1]): k for k, pt in missing_poi.items()}
            for fut in as_completed(futs):
                k = futs[fut]
                arcgis_poi_cache[k] = fut.result()
                done += 1
                if done % 150 == 0 or done == len(missing_poi):
                    save_json(arcgis_poi_cache_path, arcgis_poi_cache)
                    print(f"  arcgis poi fetched {done}/{len(missing_poi)}")
    else:
        print(f"reusing cached arcgis poi results for {len(unique_coords)} unique coordinates")

    # run three-tier classification on all 798 facilities
    report_rows = []
    manual_rows = []
    tier_counts = {}
    gov_tier_counts = {}
    updated_main_rows = []

    for row in main_rows:
        cid = row["canonical_entity_id"]
        en_name = row.get("canonical_name", "").strip()
        ar_name = ar_name_by_id.get(cid, "").strip()
        alt_name = row.get("alternate_names", "").strip()
        combined_name = f"{en_name} {ar_name} {alt_name}".strip()
        gov = row.get("governorate_assigned", "").strip()
        district = row.get("district", "").strip()
        address = row.get("address", "").strip()
        fclass = row.get("facility_class", "").strip()
        lat = parse_float(row.get("latitude_final"))
        lon = parse_float(row.get("longitude_final"))
        key = f"{lat:.6f},{lon:.6f}" if (lat is not None and lon is not None) else ""

        # step 1: count distinct raw sources matching facility at exact coordinates (<= 150 m)
        matched_sources = {}
        if lat is not None and lon is not None:
            nearby = query_grid(grid, lat, lon)
            for cand in nearby:
                dist_m = calc_km(lat, lon, cand["lat"], cand["lon"]) * 1000.0
                if dist_m > 150.0:
                    continue
                same_name = names_match(combined_name, cand["full_name"])
                # accept exact rooftop pin (<= 15 m) if medical or name matches
                exact_pin = dist_m <= 15.0 and (same_name or is_medical_text(cand["full_name"]))
                if same_name or exact_pin:
                    src = cand["source"]
                    prev = matched_sources.get(src)
                    if prev is None or dist_m < prev[0]:
                        matched_sources[src] = (round(dist_m, 1), cand["name"])

        src_list_sorted = sorted(matched_sources.keys())
        src_count = len(src_list_sorted)
        src_list_str = " | ".join(src_list_sorted) if src_list_sorted else "none_within_150m"

        # step 2: reverse lookup via osm overpass + arcgis poi + arcgis address + plus code
        ag = arcgis_cache.get(key, {}).get("arcgis", {})
        ag_gov = norm_gov(ag.get("region", ""))
        ag_city = str(ag.get("city", "")).strip()
        ag_addr = str(ag.get("match_addr", "")).strip()

        ag_poi = arcgis_poi_cache.get(key, {})
        ag_poi_name = str(ag_poi.get("name", "")).strip()
        ag_poi_dist = ag_poi.get("dist_m", 9999.0)

        best_poi_match = ""
        best_poi_dist_m = ""
        best_poi_source = ""
        nearest_osm_label = ""

        # check live osm overpass medical pois within 200 m
        if lat is not None and lon is not None and osm_grid:
            near_osm = query_grid(osm_grid, lat, lon)
            osm_hits = []
            for poi in near_osm:
                d_m = round(calc_km(lat, lon, poi["lat"], poi["lon"]) * 1000.0, 1)
                if d_m <= 200.0:
                    osm_hits.append((d_m, poi))
            osm_hits.sort(key=lambda x: x[0])
            if osm_hits:
                nearest_osm_label = f"{osm_hits[0][1]['name']} ({osm_hits[0][0]}m)"
            for d_m, poi in osm_hits:
                if names_match(combined_name, poi["full_name"]):
                    best_poi_match = poi["name"]
                    best_poi_dist_m = str(d_m)
                    best_poi_source = "osm_overpass_poi"
                    break

        # check cached photon osm reverse features within 150 m
        if not best_poi_match and key in photon_cache and photon_cache[key].get("ok"):
            for ft in photon_cache[key].get("features", []):
                ft_name = str(ft.get("name", "")).strip()
                ft_key = str(ft.get("osm_key", "")).strip().lower()
                ft_val = str(ft.get("osm_value", "")).strip().lower()
                ft_dist = ft.get("dist_m", 9999.0)
                if not nearest_osm_label and ft_name:
                    nearest_osm_label = f"{ft_name} ({ft_dist}m)"
                if ft_dist > 150.0 or not ft_name:
                    continue
                is_med_poi = (ft_val in osm_medical_values) or (ft_key == "healthcare") or is_medical_text(ft_name)
                if is_med_poi and names_match(combined_name, ft_name):
                    best_poi_match = ft_name
                    best_poi_dist_m = str(ft_dist)
                    best_poi_source = "photon_osm_poi"
                    break

        # check arcgis poi reverse lookup within 200 m
        if not best_poi_match and ag_poi_name and ag_poi_dist <= 200.0:
            if (is_medical_text(ag_poi_name) or "hospital" in str(ag_poi.get("type", "")).lower() or "clinic" in str(ag_poi.get("type", "")).lower()) and names_match(combined_name, ag_poi_name):
                best_poi_match = ag_poi_name
                best_poi_dist_m = str(ag_poi_dist)
                best_poi_source = "arcgis_poi"

        # check arcgis standard reverse match_addr for direct hospital poi name match
        if not best_poi_match and ag_addr and is_medical_text(ag_addr) and names_match(combined_name, ag_addr):
            best_poi_match = ag_addr
            best_poi_dist_m = "0.0"
            best_poi_source = "arcgis_address_poi"

        # check google plus code geometric match (<= 150 m)
        plus_delta_m = ""
        plus_ok = False
        m_olc = plus_code_re.search(address)
        if m_olc and lat is not None and lon is not None:
            pt = decode_plus_code(m_olc.group(1), lat, lon)
            if pt:
                d_m = round(calc_km(lat, lon, pt[0], pt[1]) * 1000.0, 1)
                plus_delta_m = str(d_m)
                if d_m <= 150.0:
                    plus_ok = True

        gov_ok = bool(ag_gov and ag_gov == gov and ag_gov in upper_egypt_govs)
        out_of_upper = bool(ag_gov and ag_gov not in upper_egypt_govs)

        # check if reverse address/street matches facility address or district within same governorate
        addr_tokens_match = False
        if gov_ok:
            addr_toks = tokenize(f"{address} {district}")
            rev_toks = tokenize(f"{ag_addr} {ag_city} {nearest_osm_label}")
            meaningful_overlap = (addr_toks & rev_toks) - stopwords - gov_place_tokens
            if meaningful_overlap:
                addr_tokens_match = True

        # build readable reverse_lookup_resolved_name value (never blank)
        if best_poi_match:
            resolved_name = f"{best_poi_match} [{best_poi_source}]"
        elif ag_poi_name and ag_poi_dist <= 200.0:
            resolved_name = f"{ag_poi_name} [arcgis_nearby_poi {ag_poi_dist}m]"
        elif ag_addr:
            resolved_name = f"{ag_addr} [arcgis_address]"
        elif nearest_osm_label:
            resolved_name = f"{nearest_osm_label} [osm_nearest]"
        else:
            resolved_name = "no_reverse_match"

        # assign final tier cleanly following the three-phase verification logic
        manual_reason = ""
        if out_of_upper:
            tier = "Tier_3_Manual_Review_Required"
            manual_reason = f"outside_upper_egypt ({ag_gov})"
        elif fclass == "non_clinical_or_excluded":
            tier = "Tier_3_Manual_Review_Required"
            manual_reason = "non_clinical_or_excluded_entity"
        elif src_count >= 2:
            tier = "Tier_1_Multi_Source_Confirmed"
        elif best_poi_match:
            tier = "Tier_2A_Reverse_POI_Exact_Match"
        elif plus_ok and gov_ok:
            tier = "Tier_2B_Reverse_Address_PlusCode_Match"
        else:
            tier = "Tier_3_Manual_Review_Required"
            if not gov_ok:
                manual_reason = f"gov_mismatch_or_unverified (assigned={gov}, arcgis={ag_gov or 'none'})"
            elif addr_tokens_match:
                manual_reason = "single_source_no_poi_no_plus_code (street_district_matches_only)"
            else:
                manual_reason = "single_source_no_reverse_poi_or_plus_code"

        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        gov_tier_counts.setdefault(gov, {})
        gov_tier_counts[gov][tier] = gov_tier_counts[gov].get(tier, 0) + 1

        pin_url = f"https://www.google.com/maps?q={lat},{lon}" if (lat is not None and lon is not None) else ""
        search_q = urllib.parse.quote(f"{ar_name or en_name} {district} {gov} Egypt")
        search_url = f"https://www.google.com/maps/search/?api=1&query={search_q}"

        rep = {
            "canonical_entity_id": cid,
            "canonical_name": en_name,
            "original_arabic_name": ar_name or en_name,
            "governorate_assigned": gov,
            "district": district,
            "facility_class": fclass,
            "latitude_final": row.get("latitude_final", ""),
            "longitude_final": row.get("longitude_final", ""),
            "confirming_sources_count": src_count,
            "confirming_sources_list": src_list_str,
            "reverse_lookup_resolved_name": resolved_name,
            "reverse_poi_dist_m": best_poi_dist_m or "none",
            "plus_code_delta_m": plus_delta_m or "none",
            "arcgis_gov": ag_gov or "unknown",
            "arcgis_city": ag_city or "unknown",
            "leader_verification_tier": tier,
            "manual_review_reason": manual_reason or "verified",
            "google_maps_pin_url": pin_url,
            "google_maps_name_search_url": search_url,
        }
        report_rows.append(rep)

        if tier == "Tier_3_Manual_Review_Required":
            manual_rows.append(rep)

        # attach the 4 verification columns to the main dataset row
        new_row = dict(row)
        new_row["confirming_sources_count"] = str(src_count)
        new_row["confirming_sources_list"] = src_list_str
        new_row["reverse_lookup_resolved_name"] = resolved_name
        new_row["leader_verification_tier"] = tier
        updated_main_rows.append(new_row)

    # write full three-tier verification report
    rep_fields = list(report_rows[0].keys())
    with open(full_report_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rep_fields)
        w.writeheader()
        w.writerows(report_rows)

    # write manual review queue (tier 3 only)
    with open(manual_queue_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rep_fields)
        w.writeheader()
        w.writerows(manual_rows)

    # update main dataset with the 4 new verification columns (idempotent)
    extra_cols = [
        "confirming_sources_count",
        "confirming_sources_list",
        "reverse_lookup_resolved_name",
        "leader_verification_tier",
    ]
    out_main_headers = [c for c in main_headers if c not in extra_cols] + extra_cols
    with open(main_csv_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_main_headers)
        w.writeheader()
        w.writerows(updated_main_rows)

    # write concise markdown summary report
    total = len(report_rows)
    tier_order = [
        "Tier_1_Multi_Source_Confirmed",
        "Tier_2A_Reverse_POI_Exact_Match",
        "Tier_2B_Reverse_Address_PlusCode_Match",
        "Tier_3_Manual_Review_Required",
    ]
    md_lines = [
        "# 3-Tier Multi-Source & Reverse-Lookup Verification Summary",
        "",
        f"Total facilities audited: **{total}**",
        "",
        "## Overall Tier Breakdown",
        "",
        "| Verification Tier | Count | Share |",
        "| --- | ---: | ---: |",
    ]
    for t in tier_order:
        c = tier_counts.get(t, 0)
        pct = (c / total * 100.0) if total else 0.0
        md_lines.append(f"| `{t}` | {c} | {pct:.2f}% |")

    md_lines.extend([
        "",
        "## Breakdown by Governorate",
        "",
        "| Governorate | Tier 1 (Multi-Source) | Tier 2A (Reverse POI) | Tier 2B (Plus Code + Gov) | Tier 3 (Manual Review) | Total |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for gov_name in sorted(gov_tier_counts.keys()):
        gmap = gov_tier_counts[gov_name]
        t1 = gmap.get("Tier_1_Multi_Source_Confirmed", 0)
        t2a = gmap.get("Tier_2A_Reverse_POI_Exact_Match", 0)
        t2b = gmap.get("Tier_2B_Reverse_Address_PlusCode_Match", 0)
        t3 = gmap.get("Tier_3_Manual_Review_Required", 0)
        md_lines.append(f"| {gov_name} | {t1} | {t2a} | {t2b} | {t3} | {t1 + t2a + t2b + t3} |")

    with open(summary_md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    print("")
    print(f"wrote full report: {full_report_path} ({len(report_rows)} rows)")
    print(f"wrote manual queue: {manual_queue_path} ({len(manual_rows)} rows)")
    print(f"updated main csv: {main_csv_path} ({len(updated_main_rows)} rows, {len(out_main_headers)} cols)")
    print(f"wrote summary: {summary_md_path}")
    print("tier summary:")
    for t in tier_order:
        c = tier_counts.get(t, 0)
        print(f"  {t}: {c} ({c / total * 100.0:.2f}%)")


if __name__ == "__main__":
    run_verification()
