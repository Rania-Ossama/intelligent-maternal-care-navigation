#!/usr/bin/env python3
# seven-step medical facility coordinate verification pipeline (zero ai, stdlib only)

import csv
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

base_dir = os.path.dirname(os.path.abspath(__file__))
out_dir = os.path.join(base_dir, "outputs")
cache_dir = os.path.join(out_dir, "cache")

# untouched raw inputs and shared caches from the existing verification pipeline
prev_pipeline_dir = "/home/yousefmahmoudali/Desktop/MaternaCare_Verification_Pipeline"
raw_sources_dir = os.path.join(prev_pipeline_dir, "raw_sources")
raw_baseline_csv = os.path.join(prev_pipeline_dir, "raw_inputs", "raw_facilities_en.csv")
candidate_verified_csv = os.path.join(prev_pipeline_dir, "outputs", "pure_api_verified_facilities.csv")
validation_csv = "/home/yousefmahmoudali/Desktop/GradII/Q&A/hospital_validation.csv"
master_csv = "/home/yousefmahmoudali/Desktop/GradII/datasets/facilities_sorted_by_governorate.csv"

# existing api caches to reuse without redundant network calls
shared_arcgis_cache = os.path.join(prev_pipeline_dir, "outputs", "api_cache.json")
shared_arcgis_poi_cache = os.path.join(prev_pipeline_dir, "outputs", "arcgis_poi_cache.json")
shared_osm_pois_cache = os.path.join(prev_pipeline_dir, "outputs", "osm_upper_egypt_medical_pois.json")
shared_photon_cache = os.path.join(prev_pipeline_dir, "outputs", "photon_reverse_cache.json")

# new step 5 forward lookup and step 6 building footprint caches
forward_cache_path = os.path.join(cache_dir, "arcgis_forward_cache.json")
building_cache_path = os.path.join(cache_dir, "osm_building_check_cache.json")

# output files in this dedicated seven-step folder
obs_long_csv = os.path.join(out_dir, "source_observations_long.csv")
verified_seven_steps_csv = os.path.join(out_dir, "verified_seven_steps_facilities.csv")
manual_queue_csv = os.path.join(out_dir, "manual_review_seven_steps_queue.csv")
qa_sample_csv = os.path.join(out_dir, "qa_audit_sample_40.csv")
summary_md_path = os.path.join(out_dir, "qa_pilot_and_summary.md")

olc_chars = "23456789CFGHJMPQRVWX"
olc_idx = {ch: i for i, ch in enumerate(olc_chars)}
plus_code_re = re.compile(r"\b([23456789CFGHJMPQRVWX]{4,8}\+[23456789CFGHJMPQRVWX]{2,3})\b", re.I)

upper_egypt_govs = {"Beni Suef", "Minya", "Assiut", "Sohag", "Qena", "Luxor", "Aswan"}

gov_map = {
    "بنى سويف": "Beni Suef", "بني سويف": "Beni Suef", "Bani Suwayf": "Beni Suef", "Beni Suef": "Beni Suef",
    "المنية": "Minya", "المنيا": "Minya", "El Menia": "Minya", "Al Minya": "Minya", "Minya": "Minya",
    "أسيوط": "Assiut", "اسيوط": "Assiut", "Assiout": "Assiut", "Asyut": "Assiut", "Assiut": "Assiut",
    "سوهاج": "Sohag", "Souhaj": "Sohag", "Sohag": "Sohag",
    "قنا": "Qena", "Qina": "Qena", "Qena": "Qena",
    "الأقصر": "Luxor", "الاقصر": "Luxor", "al-'Uqsur": "Luxor", "Al Uqsur": "Luxor", "Luxor": "Luxor",
    "أسوان": "Aswan", "اسوان": "Aswan", "Aswan": "Aswan",
    "الجيزة": "Giza", "الجيزه": "Giza", "Al Jizah": "Giza", "Giza": "Giza",
    "مطروح": "Marsa Matrouh", "Matruh": "Marsa Matrouh", "Marsa Matrouh": "Marsa Matrouh",
}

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

medical_poi_keywords = (
    "hospital", "clinic", "medical", "maternity", "infirmary", "dispensary",
    "health", "doctor", "sanatorium", "polyclinic", "emergency",
    "مستشفى", "مستشفي", "عيادة", "عياده", "عيادات", "مركز طبي", "وحدة صحية",
    "وحده صحيه", "رعاية صحية", "مستوصف", "مبرة", "مبره", "رمد", "حميات",
    "توليد", "نساء", "الطب", "طبي", "صحي", "صحية", "طبية", "التأمين الصحي",
    "دكتور", "دكتورة", "معمل", "اشعة", "أشعة", "صيدلية", "صيدليه",
)

strong_hospital_keywords = (
    "hospital", "مستشفى", "مستشفي", "maternity", "مستوصف", "مبرة", "مبره",
)


def calc_meters(lat1, lon1, lat2, lon2):
    # haversine geodesic distance in meters
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def decode_full_olc(code):
    # decode full google plus code to center lat, lon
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
    best_pt, best_m = None, 1e12
    for dlat in (-1, 0, 1):
        for dlon in (-1, 0, 1):
            full = encode_olc_prefix(ref_lat + dlat, ref_lon + dlon) + short_code
            try:
                clat, clon = decode_full_olc(full)
                dist = calc_meters(ref_lat, ref_lon, clat, clon)
                if dist < best_m:
                    best_m = dist
                    best_pt = (clat, clon)
            except Exception:
                continue
    return best_pt


def parse_float(val):
    # safely parse float or return none
    try:
        s = str(val or "").strip()
        return float(s) if s else None
    except Exception:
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


def norm_arabic(text):
    # normalize arabic letters and remove diacritics
    s = str(text or "")
    s = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    return s


def standardize_name(text):
    # produce clean standardized name for matching and export
    s = norm_arabic(text).lower()
    s = re.sub(r"[^\u0621-\u064aa-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokenize(text):
    # extract normalized arabic and english tokens plus cross-script aliases
    s = norm_arabic(text).lower()
    raw_tokens = re.findall(r"[\u0621-\u064a]+|[a-z0-9]+", s)
    out = set()
    for tok in raw_tokens:
        if len(tok) < 2:
            continue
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
            clean = tok
            if clean.startswith("el") and len(clean) >= 6:
                out.add(clean[2:])
            if clean.startswith("al") and len(clean) >= 6:
                out.add(clean[2:])
            out.add(clean)
    return out


def extract_type_tags(tokens):
    # extract canonical facility specialty tags
    found = set()
    for tag, words in type_groups.items():
        if tokens & words:
            found.add(tag)
    return found


def names_match(name_a, name_b, strict=False):
    # check whether two facility names refer to the same medical facility
    toks_a = tokenize(name_a)
    toks_b = tokenize(name_b)
    if not toks_a or not toks_b:
        return False

    core_a = {t for t in toks_a if t not in stopwords and len(t) >= 3}
    core_b = {t for t in toks_b if t not in stopwords and len(t) >= 3}
    shared = core_a & core_b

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

    types_a = extract_type_tags(toks_a)
    types_b = extract_type_tags(toks_b)
    exclusive_specs = {"eye", "fever", "chest", "mental", "oncology", "heart"}
    if (types_a & exclusive_specs) and (types_b & exclusive_specs):
        if not (types_a & types_b):
            return False

    distinctive_shared = shared - gov_place_tokens
    if distinctive_shared:
        if strict and len(distinctive_shared) == 1:
            # in strict mode, reject single generic word matches without type agreement
            only_tok = next(iter(distinctive_shared))
            if only_tok in {"general", "central", "university", "teaching", "maternity", "pediatric"}:
                return bool(shared & gov_place_tokens)
        return True

    if types_a and types_b and (types_a & types_b):
        return True
    return False


def is_medical_text(text):
    # return true if text contains arabic or english medical keywords
    s = norm_arabic(text).lower()
    for kw in medical_poi_keywords:
        if norm_arabic(kw).lower() in s:
            return True
    return False


def is_strong_hospital_text(text):
    # return true if text explicitly names a hospital
    s = norm_arabic(text).lower()
    for kw in strong_hospital_keywords:
        if norm_arabic(kw).lower() in s:
            return True
    return False


def classify_upstream_provider(source_dataset, raw_coord_source, coord_status):
    # map dataset coordinate_source string to canonical independent upstream provider
    cs = str(raw_coord_source or "").strip().lower()
    st = str(coord_status or "").strip().lower()

    if "imputed" in cs or "approx_city_centre" in st or "imputed" in st:
        return "Imputed_Centroid_Fallback"
    if "google" in cs or "native_google" in st or source_dataset == "google_maps_scrape":
        return "Google_Maps"
    if "osm" in cs or "nominatim" in cs or "native_osm" in st or source_dataset == "osm_healthsites":
        return "OpenStreetMap"
    if "smc" in cs or "native_smc" in st or source_dataset == "smc_registry":
        return "SMC_Official_Portal"
    if "university" in cs or "campus" in cs:
        return "University_Campus_Anchor"
    return f"Other_{source_dataset}"


def load_all_raw_source_records():
    # load all 8 raw source files preserving upstream coordinate provider lineage
    source_specs = [
        ("google_maps_scrape", "upper_egypt_hospitals_scraped.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
        ("osm_healthsites", "egypt.csv", "Y", "X", "osm_id", "name", "operator", "amenity"),
        ("mohp_registry", "mohp_upper_egypt_hospitals.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
        ("uhia_registry", "uhia_upper_egypt_hospitals.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
        ("smc_registry", "smc_hospitals_target_govs.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
        ("minya_registry", "minya_hospitals.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
        ("qena_registry", "qena_hospitals.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
        ("university_registry", "university_hospitals_with_provenance_beni_suef_qena_luxor_aswan_fayoum.csv", "latitude", "longitude", "hospital_id", "hospital_name", "normalized_name", "alternate_names"),
    ]

    records = []
    for src_tag, fname, lat_c, lon_c, id_c, n1, n2, n3 in source_specs:
        fpath = os.path.join(raw_sources_dir, fname)
        if not os.path.exists(fpath):
            continue
        with open(fpath, "r", encoding="utf-8-sig", newline="") as f:
            for idx, row in enumerate(csv.DictReader(f), 1):
                lat = parse_float(row.get(lat_c))
                lon = parse_float(row.get(lon_c))
                if lat is None or lon is None:
                    continue
                if not (21.5 <= lat <= 31.5 and 24.0 <= lon <= 35.0):
                    continue

                c_status = str(row.get("coordinate_status", "native_osm" if src_tag == "osm_healthsites" else "")).strip()
                c_source = str(row.get("coordinate_source", "OSM" if src_tag == "osm_healthsites" else "")).strip()
                c_unc = parse_float(row.get("coord_uncertainty_km"))

                is_centroid = (
                    "approx_city_centre" in c_status.lower()
                    or "imputed" in c_status.lower()
                    or "imputed" in c_source.lower()
                    or (c_unc is not None and c_unc > 2.0)
                )
                upstream = classify_upstream_provider(src_tag, c_source, c_status)

                full_name = " ".join(
                    str(row.get(c, "")).strip()
                    for c in (n1, n2, n3)
                    if str(row.get(c, "")).strip()
                )
                primary_name = str(row.get(n1, "")).strip() or full_name
                obs_gov = norm_gov(row.get("governorate", "") or row.get("addr_city", ""))

                records.append({
                    "source_dataset": src_tag,
                    "source_record_id": str(row.get(id_c, "")).strip() or f"{src_tag}_{idx}",
                    "upstream_provider": upstream,
                    "coordinate_status": c_status or "raw_source",
                    "is_centroid_fallback": is_centroid,
                    "obs_name": primary_name,
                    "obs_full_name": full_name,
                    "obs_gov": obs_gov,
                    "lat": lat,
                    "lon": lon,
                })
    return records


def build_spatial_grid(records, cell_deg=0.02):
    # bucket points into ~2.2km grid cells for fast neighborhood lookup
    grid = {}
    for rec in records:
        gx = int(math.floor(rec["lat"] / cell_deg))
        gy = int(math.floor(rec["lon"] / cell_deg))
        grid.setdefault((gx, gy), []).append(rec)
    return grid


def query_grid(grid, lat, lon, cell_deg=0.02, radius_cells=1):
    # return points inside surrounding grid cells
    gx = int(math.floor(lat / cell_deg))
    gy = int(math.floor(lon / cell_deg))
    out = []
    for dx in range(-radius_cells, radius_cells + 1):
        for dy in range(-radius_cells, radius_cells + 1):
            out.extend(grid.get((gx + dx, gy + dy), ()))
    return out


def load_json_safe(path):
    # load json file or return empty dict
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_json(path, obj):
    # save json with utf-8 encoding
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def fetch_arcgis_forward(query_text):
    # query esri arcgis forward geocoder for facility name + district + governorate
    params = urllib.parse.urlencode({
        "f": "json",
        "singleLine": query_text,
        "countryCode": "EGY",
        "maxLocations": "3",
        "outFields": "PlaceName,Match_addr,Type,City,Region",
    })
    url = f"https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "MaternaCareSevenStepVerifier/1.0"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cands = []
            for c in data.get("candidates", []):
                loc = c.get("location", {})
                attrs = c.get("attributes", {})
                if "y" in loc and "x" in loc:
                    cands.append({
                        "score": c.get("score", 0),
                        "lat": float(loc["y"]),
                        "lon": float(loc["x"]),
                        "name": attrs.get("PlaceName", "") or c.get("address", ""),
                        "addr": attrs.get("Match_addr", "") or c.get("address", ""),
                        "type": attrs.get("Type", ""),
                        "region": attrs.get("Region", ""),
                        "city": attrs.get("City", ""),
                    })
            return {"ok": True, "candidates": cands}
        except Exception as exc:
            if attempt == 1:
                return {"ok": False, "error": str(exc), "candidates": []}
            time.sleep(0.3)


def point_in_polygon(lat, lon, geom):
    # ray-casting point-in-polygon check for osm building way geometry
    if not geom or len(geom) < 3:
        return False
    inside = False
    n = len(geom)
    j = n - 1
    for i in range(n):
        yi, xi = geom[i]["lat"], geom[i]["lon"]
        yj, xj = geom[j]["lat"], geom[j]["lon"]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def min_dist_to_geom_m(lat, lon, geom):
    # minimum haversine distance in meters to polygon vertices and centroid
    if not geom:
        return 9999.0
    best = 9999.0
    sum_lat, sum_lon = 0.0, 0.0
    for pt in geom:
        plat, plon = pt["lat"], pt["lon"]
        sum_lat += plat
        sum_lon += plon
        d = calc_meters(lat, lon, plat, plon)
        if d < best:
            best = d
    c_d = calc_meters(lat, lon, sum_lat / len(geom), sum_lon / len(geom))
    return min(best, c_d)


def fetch_osm_building_checks(unique_coords):
    # batch-query osm overpass api for building footprints within 35m of each coordinate
    cache = load_json_safe(building_cache_path)
    missing = [
        (k, pt) for k, pt in unique_coords.items()
        if k not in cache or cache[k].get("status") == "OVERPASS_UNAVAILABLE"
    ]
    if not missing:
        print(f"reusing cached osm building footprint checks for {len(unique_coords)} coordinates")
        return cache

    print(f"querying live osm overpass api for building footprints around {len(missing)} coordinates...")
    endpoints = [
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
    ]
    batch_size = 20
    total_batches = (len(missing) + batch_size - 1) // batch_size

    for b_idx in range(total_batches):
        batch = missing[b_idx * batch_size: (b_idx + 1) * batch_size]
        clauses = []
        for _, (lat, lon) in batch:
            clauses.append(f'way["building"](around:35,{lat:.6f},{lon:.6f});')
        q = "[out:json][timeout:25];\n(\n" + "\n".join(clauses) + "\n);\nout geom tags;"
        payload = urllib.parse.urlencode({"data": q}).encode("utf-8")

        elements = None
        for ep in endpoints:
            try:
                req = urllib.request.Request(
                    ep,
                    data=payload,
                    headers={"User-Agent": "MaternaCareSevenStepVerifier/1.0"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                elements = data.get("elements", [])
                break
            except Exception as exc:
                print(f"  building batch {b_idx + 1}/{total_batches} failed on {ep}: {exc}")
                time.sleep(0.8)

        if elements is None:
            for k, _ in batch:
                cache[k] = {"status": "OVERPASS_UNAVAILABLE", "dist_m": ""}
        else:
            # evaluate ray-casting intersection and nearest building distance for each point in batch
            for k, (lat, lon) in batch:
                inside_any = False
                inside_hosp = False
                best_d = 9999.0
                for el in elements:
                    geom = el.get("geometry", [])
                    if not geom:
                        continue
                    # fast bounding check before polygon math
                    first = geom[0]
                    if abs(first["lat"] - lat) > 0.01 or abs(first["lon"] - lon) > 0.01:
                        continue
                    tags = el.get("tags", {})
                    if point_in_polygon(lat, lon, geom):
                        inside_any = True
                        if tags.get("amenity") in ("hospital", "clinic") or tags.get("building") == "hospital":
                            inside_hosp = True
                        best_d = 0.0
                        break
                    d_m = min_dist_to_geom_m(lat, lon, geom)
                    if d_m < best_d:
                        best_d = d_m

                if inside_hosp:
                    status = "INSIDE_HOSPITAL_FOOTPRINT"
                elif inside_any:
                    status = "INSIDE_BUILDING_POLYGON"
                elif best_d <= 35.0:
                    status = f"NEAR_BUILDING ({best_d:.1f}m)"
                else:
                    status = "NO_OSM_BUILDING_MAPPED"
                cache[k] = {"status": status, "dist_m": "" if best_d > 500 else round(best_d, 1)}

        save_json(building_cache_path, cache)
        print(f"  osm building batch {b_idx + 1}/{total_batches} done ({len(cache)} cached)")
        time.sleep(0.5)

    return cache


def cluster_and_medoid(points, eps_m=150.0):
    # group coordinate points into connected components within eps_m and pick medoid without averaging
    n = len(points)
    if n == 0:
        return [], None, [], ""
    if n == 1:
        return [points], points[0], [], "single_provider_point"

    # compute pairwise distances
    dists = [[0.0] * n for _ in range(n)]
    pair_vals = []
    for i in range(n):
        for j in range(i + 1, n):
            d = calc_meters(points[i]["lat"], points[i]["lon"], points[j]["lat"], points[j]["lon"])
            dists[i][j] = d
            dists[j][i] = d
            pair_vals.append(d)

    pair_vals.sort()
    mid = len(pair_vals) // 2
    med_d = pair_vals[mid] if len(pair_vals) % 2 == 1 else (pair_vals[mid - 1] + pair_vals[mid]) / 2.0
    summary = f"min={pair_vals[0]:.1f}m; median={med_d:.1f}m; max={pair_vals[-1]:.1f}m (n_providers={n})"

    # connected components at eps_m (dbscan with min_samples=1)
    visited = [False] * n
    clusters = []
    for i in range(n):
        if visited[i]:
            continue
        comp = []
        stack = [i]
        visited[i] = True
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in range(n):
                if not visited[nxt] and dists[cur][nxt] <= eps_m:
                    visited[nxt] = True
                    stack.append(nxt)
        clusters.append(comp)

    clusters.sort(key=lambda c: -len(c))
    main_comp = clusters[0]

    # select medoid inside largest cluster (observed point minimizing sum of distances)
    best_idx = main_comp[0]
    best_sum = 1e18
    for i in main_comp:
        s = sum(dists[i][j] for j in main_comp)
        if s < best_sum:
            best_sum = s
            best_idx = i
    medoid = points[best_idx]

    outliers = []
    for comp in clusters[1:]:
        for idx in comp:
            d_med = dists[idx][best_idx]
            outliers.append((points[idx], round(d_med, 1)))

    return clusters, medoid, outliers, summary


def run_seven_steps():
    # execute all seven verification steps and write dedicated outputs
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)
    today_str = date.today().isoformat()

    # load untouched raw baseline (0530425), pure-api candidates, arabic names, and master class info
    with open(raw_baseline_csv, "r", encoding="utf-8-sig", newline="") as f:
        raw_by_id = {r["canonical_entity_id"]: r for r in csv.DictReader(f)}

    with open(candidate_verified_csv, "r", encoding="utf-8-sig", newline="") as f:
        cand_rows = list(csv.DictReader(f))

    ar_by_id = {}
    if os.path.exists(validation_csv):
        with open(validation_csv, "r", encoding="utf-8-sig", newline="") as f:
            ar_by_id = {r["canonical_entity_id"]: r.get("original_arabic_name", "").strip() for r in csv.DictReader(f)}

    master_class_by_id = {}
    if os.path.exists(master_csv):
        with open(master_csv, "r", encoding="utf-8-sig", newline="") as f:
            master_class_by_id = {r["canonical_entity_id"]: r.get("facility_class", "").strip() for r in csv.DictReader(f)}

    print(f"loaded {len(cand_rows)} candidate facilities and {len(raw_by_id)} raw 0530425 baselines")

    # step 1: load all 8 raw source registries with upstream provider lineage
    raw_obs_all = load_all_raw_source_records()
    obs_grid = build_spatial_grid(raw_obs_all, cell_deg=0.02)
    print(f"loaded {len(raw_obs_all)} raw source observations across 8 files")

    # load shared reverse lookup caches
    arcgis_cache = load_json_safe(shared_arcgis_cache)
    arcgis_poi_cache = load_json_safe(shared_arcgis_poi_cache)
    osm_pois = load_json_safe(shared_osm_pois_cache)
    if not isinstance(osm_pois, list):
        osm_pois = []
    osm_poi_grid = build_spatial_grid(osm_pois, cell_deg=0.02)
    photon_cache = load_json_safe(shared_photon_cache)

    # step 5b: run forward lookup via esri arcgis findAddressCandidates (cached)
    forward_cache = load_json_safe(forward_cache_path)
    forward_queries = {}
    for row in cand_rows:
        cid = row["canonical_entity_id"]
        ar_name = ar_by_id.get(cid, "").strip()
        en_name = row.get("canonical_name", "").strip()
        dist = row.get("district", "").strip()
        gov = row.get("governorate_assigned", "").strip()
        q_name = ar_name if ar_name else en_name
        q_str = f"{q_name}, {dist}, {gov}, Egypt"
        forward_queries[cid] = q_str

    missing_fwd = {q for q in forward_queries.values() if q not in forward_cache}
    if missing_fwd:
        print(f"querying live esri arcgis forward lookup for {len(missing_fwd)} unique facility queries...")
        done = 0
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = {pool.submit(fetch_arcgis_forward, q): q for q in missing_fwd}
            for fut in as_completed(futs):
                q = futs[fut]
                forward_cache[q] = fut.result()
                done += 1
                if done % 150 == 0 or done == len(missing_fwd):
                    save_json(forward_cache_path, forward_cache)
                    print(f"  arcgis forward fetched {done}/{len(missing_fwd)}")
    else:
        print(f"reusing cached esri arcgis forward lookup for {len(forward_queries)} queries")

    # step 6b: run osm building footprint check (cached)
    unique_coords = {}
    for row in cand_rows:
        lat = parse_float(row.get("latitude_final"))
        lon = parse_float(row.get("longitude_final"))
        if lat is not None and lon is not None:
            unique_coords[f"{lat:.6f},{lon:.6f}"] = (lat, lon)
    building_cache = fetch_osm_building_checks(unique_coords)

    # process all 798 facilities through steps 1 to 7
    obs_long_rows = []
    final_rows = []
    manual_rows = []
    status_counts = {}
    gov_status_counts = {}

    # index raw observations by governorate for broader same-facility outlier checks
    obs_by_gov = {}
    for rec in raw_obs_all:
        if rec["obs_gov"]:
            obs_by_gov.setdefault(rec["obs_gov"], []).append(rec)

    for row in cand_rows:
        cid = row["canonical_entity_id"]
        raw_row = raw_by_id.get(cid, {})
        en_name = row.get("canonical_name", "").strip()
        ar_name = ar_by_id.get(cid, "").strip()
        alt_name = row.get("alternate_names", "").strip()
        orig_name = ar_name or en_name
        std_name = standardize_name(f"{en_name} {ar_name}")
        combined_name = f"{en_name} {ar_name} {alt_name}".strip()

        gov = row.get("governorate_assigned", "").strip()
        district = row.get("district", "").strip()
        address = row.get("address", "").strip()
        fclass = master_class_by_id.get(cid, row.get("facility_class", "").strip())

        orig_lat = parse_float(raw_row.get("latitude_final"))
        orig_lon = parse_float(raw_row.get("longitude_final"))
        cand_lat = parse_float(row.get("latitude_final"))
        cand_lon = parse_float(row.get("longitude_final"))
        key = f"{cand_lat:.6f},{cand_lon:.6f}" if (cand_lat is not None and cand_lon is not None) else ""

        # step 1 & step 2: link raw observations across the 8 sources
        linked_obs = []
        seen_obs_keys = set()

        # pass a: spatial neighborhood (<= 2.5 km) with name or exact rooftop pin match
        if cand_lat is not None and cand_lon is not None:
            near_cands = query_grid(obs_grid, cand_lat, cand_lon, cell_deg=0.02, radius_cells=1)
            for ob in near_cands:
                d_m = round(calc_meters(cand_lat, cand_lon, ob["lat"], ob["lon"]), 1)
                if d_m > 2500.0:
                    continue
                n_match = names_match(combined_name, ob["obs_full_name"], strict=(d_m > 150.0))
                exact_pin = (d_m <= 15.0) and (not ob["is_centroid_fallback"]) and (n_match or is_medical_text(ob["obs_full_name"]))
                if n_match or exact_pin:
                    okey = (ob["source_dataset"], ob["source_record_id"])
                    if okey not in seen_obs_keys:
                        seen_obs_keys.add(okey)
                        linked_obs.append((ob, d_m, "exact_pin" if (exact_pin and not n_match) else "name_and_proximity"))

        # pass b: check non-centroid records in same governorate with strict name match to catch >2.5km outliers
        if cand_lat is not None and cand_lon is not None and gov in obs_by_gov:
            for ob in obs_by_gov[gov]:
                okey = (ob["source_dataset"], ob["source_record_id"])
                if okey in seen_obs_keys:
                    continue
                if names_match(combined_name, ob["obs_full_name"], strict=True):
                    d_m = round(calc_meters(cand_lat, cand_lon, ob["lat"], ob["lon"]), 1)
                    if d_m <= 15000.0 or ob["is_centroid_fallback"]:
                        seen_obs_keys.add(okey)
                        linked_obs.append((ob, d_m, "same_gov_strict_name"))

        # keep closest observation per raw source dataset for clean long table
        best_per_dataset = {}
        for ob, d_m, basis in linked_obs:
            ds = ob["source_dataset"]
            prev = best_per_dataset.get(ds)
            if prev is None or d_m < prev[1]:
                best_per_dataset[ds] = (ob, d_m, basis)

        for ds, (ob, d_m, basis) in sorted(best_per_dataset.items()):
            obs_long_rows.append({
                "facility_id": cid,
                "facility_name_original": orig_name,
                "facility_name_standardized": std_name,
                "source_dataset": ds,
                "source_record_id": ob["source_record_id"],
                "upstream_coordinate_provider": ob["upstream_provider"],
                "coordinate_status": ob["coordinate_status"],
                "is_centroid_fallback": str(ob["is_centroid_fallback"]),
                "obs_name_original": ob["obs_name"],
                "obs_governorate": ob["obs_gov"] or gov,
                "obs_latitude": ob["lat"],
                "obs_longitude": ob["lon"],
                "dist_to_target_m": d_m,
                "match_basis": basis,
            })

        # step 3: separate facility_source_count from upstream-deduplicated coordinate_source_count
        facility_source_count = len(best_per_dataset)
        provider_best = {}
        shared_provider_datasets = {}
        for ds, (ob, d_m, basis) in best_per_dataset.items():
            if ob["is_centroid_fallback"]:
                continue
            prov = ob["upstream_provider"]
            shared_provider_datasets.setdefault(prov, []).append(ds)
            prev = provider_best.get(prov)
            if prev is None or d_m < prev["dist_m"]:
                provider_best[prov] = {
                    "provider": prov,
                    "dataset": ds,
                    "lat": ob["lat"],
                    "lon": ob["lon"],
                    "dist_m": d_m,
                    "name": ob["obs_name"],
                }

        coord_sources_list = sorted(provider_best.keys())
        coord_source_count = len(coord_sources_list)
        coord_sources_str = " | ".join(coord_sources_list) if coord_sources_list else "none_non_centroid"

        # step 4: pairwise geodesic distances, clustering (150m), medoid selection, and outlier flagging
        prov_points = [provider_best[p] for p in coord_sources_list]
        clusters, medoid, outliers, pairwise_summary = cluster_and_medoid(prov_points, eps_m=150.0)

        agreeing_provider_count = len(clusters[0]) if clusters else 0
        if medoid:
            med_lat = medoid["lat"]
            med_lon = medoid["lon"]
            cluster_id = f"CL_{cid}" if agreeing_provider_count >= 2 else "SINGLETON"
        else:
            med_lat = cand_lat
            med_lon = cand_lon
            cluster_id = "NO_SOURCE_POINT"

        severe_outliers = [(o, d) for (o, d) in outliers if d > 500.0]

        # step 5a: reverse lookup (named poi priority: osm overpass -> photon -> arcgis poi -> arcgis addr)
        ag = arcgis_cache.get(key, {}).get("arcgis", {})
        ag_gov = norm_gov(ag.get("region", ""))
        ag_city = str(ag.get("city", "")).strip()
        ag_addr = str(ag.get("match_addr", "")).strip()

        ag_poi = arcgis_poi_cache.get(key, {})
        ag_poi_name = str(ag_poi.get("name", "")).strip()
        ag_poi_dist = ag_poi.get("dist_m", 9999.0)

        rev_provider = "none"
        rev_name = "no_reverse_match"
        rev_dist_m = "none"
        rev_exact_match = False
        rev_conflict_other_hospital = False

        # check osm overpass medical pois within 200m
        if cand_lat is not None and cand_lon is not None and osm_poi_grid:
            near_osm = query_grid(osm_poi_grid, cand_lat, cand_lon, cell_deg=0.02, radius_cells=1)
            osm_hits = []
            for poi in near_osm:
                d_m = round(calc_meters(cand_lat, cand_lon, poi["lat"], poi["lon"]), 1)
                if d_m <= 200.0:
                    osm_hits.append((d_m, poi))
            osm_hits.sort(key=lambda x: x[0])
            for d_m, poi in osm_hits:
                if names_match(combined_name, poi["full_name"]):
                    rev_provider = "OSM_Overpass_POI"
                    rev_name = poi["name"]
                    rev_dist_m = str(d_m)
                    rev_exact_match = True
                    break
            if not rev_exact_match and osm_hits and osm_hits[0][0] <= 40.0:
                nearest_poi = osm_hits[0][1]
                if is_strong_hospital_text(nearest_poi["name"]):
                    rev_provider = "OSM_Overpass_POI"
                    rev_name = nearest_poi["name"]
                    rev_dist_m = str(osm_hits[0][0])
                    rev_conflict_other_hospital = True

        # check arcgis poi reverse lookup
        if not rev_exact_match and ag_poi_name and ag_poi_dist <= 200.0:
            is_med_ag = (
                is_medical_text(ag_poi_name)
                or "hospital" in str(ag_poi.get("type", "")).lower()
                or "clinic" in str(ag_poi.get("type", "")).lower()
            )
            if is_med_ag and names_match(combined_name, ag_poi_name):
                rev_provider = "Esri_ArcGIS_POI"
                rev_name = ag_poi_name
                rev_dist_m = str(ag_poi_dist)
                rev_exact_match = True
                rev_conflict_other_hospital = False
            elif not rev_conflict_other_hospital and ag_poi_dist <= 35.0 and is_strong_hospital_text(ag_poi_name):
                rev_provider = "Esri_ArcGIS_POI"
                rev_name = ag_poi_name
                rev_dist_m = str(ag_poi_dist)
                rev_conflict_other_hospital = True

        # check arcgis address poi fallback
        if not rev_exact_match and ag_addr and is_medical_text(ag_addr) and names_match(combined_name, ag_addr):
            rev_provider = "Esri_ArcGIS_Address_POI"
            rev_name = ag_addr
            rev_dist_m = "0.0"
            rev_exact_match = True
            rev_conflict_other_hospital = False

        # record nearest non-matching reverse address/poi for audit traceability
        if rev_provider == "none":
            if ag_poi_name and ag_poi_dist <= 200.0:
                rev_provider = "Esri_ArcGIS_Nearby_POI"
                rev_name = ag_poi_name
                rev_dist_m = str(ag_poi_dist)
            elif ag_addr:
                rev_provider = "Esri_ArcGIS_Address"
                rev_name = ag_addr
                rev_dist_m = "0.0"

        # step 5b: forward lookup evaluation (esri arcgis findAddressCandidates)
        fwd_q = forward_queries[cid]
        fwd_res = forward_cache.get(fwd_q, {})
        fwd_provider = "none"
        fwd_lat = "none"
        fwd_lon = "none"
        fwd_dist_m = "none"
        fwd_exact_match = False
        fwd_conflict = False

        if cand_lat is not None and cand_lon is not None and fwd_res.get("ok"):
            best_fwd = None
            for c in fwd_res.get("candidates", []):
                c_gov = norm_gov(c.get("region", ""))
                if c_gov and c_gov != gov:
                    continue
                c_name = f"{c.get('name', '')} {c.get('addr', '')}"
                if names_match(combined_name, c_name, strict=True) and is_medical_text(c_name):
                    d_m = round(calc_meters(cand_lat, cand_lon, c["lat"], c["lon"]), 1)
                    if best_fwd is None or d_m < best_fwd[0]:
                        best_fwd = (d_m, c)
            if best_fwd:
                d_m, c = best_fwd
                fwd_provider = "Esri_ArcGIS_Forward_POI"
                fwd_lat = f"{c['lat']:.6f}"
                fwd_lon = f"{c['lon']:.6f}"
                fwd_dist_m = str(d_m)
                if d_m <= 250.0:
                    fwd_exact_match = True
                elif d_m > 1000.0:
                    fwd_conflict = True

        # check google plus code geometric consistency (<= 150m)
        plus_ok = False
        plus_delta_m = None
        m_olc = plus_code_re.search(address)
        if m_olc and cand_lat is not None and cand_lon is not None:
            pt = decode_plus_code(m_olc.group(1), cand_lat, cand_lon)
            if pt:
                plus_delta_m = round(calc_meters(cand_lat, cand_lon, pt[0], pt[1]), 1)
                if plus_delta_m <= 150.0:
                    plus_ok = True

        # step 6: gis spatial checks (admin boundary + osm building footprint)
        if ag_gov and ag_gov not in upper_egypt_govs:
            admin_check = f"FAIL_OUTSIDE_UPPER_EGYPT ({ag_gov})"
            admin_pass = False
        elif ag_gov and ag_gov != gov:
            admin_check = f"FAIL_GOV_MISMATCH (assigned={gov}; arcgis={ag_gov})"
            admin_pass = False
        elif ag_gov == gov:
            dist_toks = tokenize(district)
            city_toks = tokenize(f"{ag_city} {ag_addr}")
            if (dist_toks & city_toks) - stopwords:
                admin_check = "PASS_GOV_AND_DISTRICT"
            else:
                admin_check = "PASS_GOV_ONLY"
            admin_pass = True
        else:
            admin_check = "UNKNOWN_ADMIN"
            admin_pass = False

        bldg_info = building_cache.get(key, {})
        bldg_check = bldg_info.get("status", "NO_OSM_BUILDING_MAPPED")
        bldg_hit = bldg_check.startswith("INSIDE_") or bldg_check.startswith("NEAR_BUILDING")

        # step 7: assign transparent evidence-based status matching guide table
        notes = []
        for prov, ds_list in shared_provider_datasets.items():
            if len(ds_list) > 1:
                notes.append(f"dedup_shared_provider({prov}: {'+'.join(sorted(ds_list))})")
        if orig_lat is not None and cand_lat is not None:
            shift_orig_m = round(calc_meters(orig_lat, orig_lon, cand_lat, cand_lon), 1)
            if shift_orig_m > 20.0:
                notes.append(f"fixed_from_raw_0530425_shift={shift_orig_m}m")
        if plus_ok:
            notes.append(f"plus_code_ok={plus_delta_m}m")
        if severe_outliers:
            out_txt = "; ".join(f"{o['provider']}({d}m)" for o, d in severe_outliers)
            notes.append(f"source_outlier={out_txt}")

        if not admin_pass:
            status = "Conflict / outlier"
            notes.append(f"admin_fail={admin_check}")
        elif fclass == "non_clinical_or_excluded":
            status = "Conflict / outlier"
            notes.append("non_clinical_or_excluded_entity")
        elif severe_outliers and agreeing_provider_count < 2:
            status = "Conflict / outlier"
            notes.append("independent_sources_disagree_over_500m")
        elif rev_conflict_other_hospital and agreeing_provider_count < 2 and not fwd_exact_match:
            status = "Conflict / outlier"
            notes.append(f"reverse_identifies_other_hospital({rev_name})")
        elif agreeing_provider_count >= 2:
            status = "Cross-source corroborated"
            notes.append(f"{agreeing_provider_count}_independent_providers_within_150m")
        elif rev_exact_match or fwd_exact_match:
            status = "Map corroborated"
            if rev_exact_match and fwd_exact_match:
                notes.append("both_reverse_and_forward_poi_match")
            elif rev_exact_match:
                notes.append(f"reverse_poi_match({rev_provider})")
            else:
                notes.append(f"forward_poi_match({fwd_dist_m}m)")
        elif fwd_conflict and not plus_ok:
            status = "Conflict / outlier"
            notes.append(f"forward_candidate_far({fwd_dist_m}m)")
        elif plus_ok or (bldg_hit and admin_check == "PASS_GOV_AND_DISTRICT"):
            status = "Probable"
            if plus_ok and bldg_hit:
                notes.append("plus_code_and_osm_building_footprint_match")
            elif plus_ok:
                notes.append("google_plus_code_rooftop_match_only")
            else:
                notes.append("osm_building_footprint_and_district_match_only")
        else:
            status = "Unverified"
            notes.append("single_source_no_independent_poi_or_footprint_corroboration")

        # preserve original coords and never overwrite conflicts with guesses
        if status == "Conflict / outlier":
            ver_lat = "pending_manual_review"
            ver_lon = "pending_manual_review"
        elif status == "Cross-source corroborated" and med_lat is not None:
            ver_lat = f"{med_lat:.6f}"
            ver_lon = f"{med_lon:.6f}"
        elif status == "Unverified":
            ver_lat = f"{orig_lat:.6f}" if orig_lat is not None else "none"
            ver_lon = f"{orig_lon:.6f}" if orig_lon is not None else "none"
        else:
            ver_lat = f"{cand_lat:.6f}" if cand_lat is not None else "none"
            ver_lon = f"{cand_lon:.6f}" if cand_lon is not None else "none"

        pin_url = f"https://www.google.com/maps?q={cand_lat},{cand_lon}" if cand_lat is not None else ""
        search_q = urllib.parse.quote(f"{orig_name} {district} {gov} Egypt")
        search_url = f"https://www.google.com/maps/search/?api=1&query={search_q}"
        osm_url = f"https://www.openstreetmap.org/?mlat={cand_lat}&mlon={cand_lon}#map=18/{cand_lat}/{cand_lon}"
        ev_urls = f"{pin_url} | {search_url} | {osm_url}"

        out_record = {
            "facility_id": cid,
            "facility_name_original": orig_name,
            "latitude_original": f"{orig_lat:.6f}" if orig_lat is not None else "none",
            "longitude_original": f"{orig_lon:.6f}" if orig_lon is not None else "none",
            "facility_source_count": str(facility_source_count),
            "coordinate_source_count": str(coord_source_count),
            "coordinate_sources": coord_sources_str,
            "pairwise_distance_summary_m": pairwise_summary or "none",
            "cluster_id": cluster_id,
            "coordinate_medoid_latitude": f"{med_lat:.6f}" if med_lat is not None else "none",
            "coordinate_medoid_longitude": f"{med_lon:.6f}" if med_lon is not None else "none",
            "reverse_lookup_provider": rev_provider,
            "reverse_lookup_name": rev_name,
            "reverse_lookup_distance_m": rev_dist_m,
            "forward_lookup_provider": fwd_provider,
            "forward_lookup_latitude": fwd_lat,
            "forward_lookup_longitude": fwd_lon,
            "forward_lookup_distance_m": fwd_dist_m,
            "admin_boundary_check": admin_check,
            "building_footprint_check": bldg_check,
            "verification_status": status,
            "verified_latitude": ver_lat,
            "verified_longitude": ver_lon,
            "evidence_urls": ev_urls,
            "verification_notes": "; ".join(notes) if notes else "verified",
            "reviewer": "automated_seven_step_pipeline" if status in ("Cross-source corroborated", "Map corroborated", "Probable") else "pending_manual_review",
            "review_date": today_str if status in ("Cross-source corroborated", "Map corroborated", "Probable") else "pending_manual_review",
        }
        final_rows.append(out_record)

        if status in ("Conflict / outlier", "Unverified"):
            manual_rows.append(out_record)

        status_counts[status] = status_counts.get(status, 0) + 1
        gov_status_counts.setdefault(gov, {})
        gov_status_counts[gov][status] = gov_status_counts[gov].get(status, 0) + 1

    # write step 1 source observation long table
    with open(obs_long_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(obs_long_rows[0].keys()))
        w.writeheader()
        w.writerows(obs_long_rows)

    # write main 27-column verified dataset
    exact_27_cols = list(final_rows[0].keys())
    with open(verified_seven_steps_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=exact_27_cols)
        w.writeheader()
        w.writerows(final_rows)

    # write exception-based manual review queue
    with open(manual_queue_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=exact_27_cols)
        w.writeheader()
        w.writerows(manual_rows)

    # build stratified 40-row qa audit sample per section 5 of the guide
    quotas = [
        ("Cross-source corroborated", 10),
        ("Map corroborated", 10),
        ("Probable", 10),
        ("Conflict / outlier", 5),
        ("Unverified", 5),
    ]
    qa_sample = []
    for st, quota in quotas:
        group = [r for r in final_rows if r["verification_status"] == st]
        if not group:
            continue
        step = max(1, len(group) // quota)
        picked = group[::step][:quota]
        for r in picked:
            q_rec = dict(r)
            q_rec["human_audit_verdict"] = "pending_audit"
            q_rec["human_audit_notes"] = "pending_audit"
            qa_sample.append(q_rec)

    with open(qa_sample_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(qa_sample[0].keys()))
        w.writeheader()
        w.writerows(qa_sample)

    # write qa pilot and summary markdown report
    total = len(final_rows)
    manual_rate = (len(manual_rows) / total * 100.0) if total else 0.0
    status_order = [
        "Cross-source corroborated",
        "Map corroborated",
        "Probable",
        "Conflict / outlier",
        "Unverified",
        "Field verified",
    ]
    md = [
        "# Seven-Step Coordinate Verification & QA Pilot Summary",
        "",
        f"Run date: `{today_str}` | Total facilities processed: **{total}** | Source observations logged: **{len(obs_long_rows)}**",
        "",
        "## Overall Status Breakdown (Step 7)",
        "",
        "| Verification Status | Count | Share |",
        "| --- | ---: | ---: |",
    ]
    for st in status_order:
        c = status_counts.get(st, 0)
        md.append(f"| `{st}` | {c} | {c / total * 100.0:.2f}% |")

    md.extend([
        "",
        "## Pipeline Metrics (Section 5)",
        "",
        f"- Automated desk-corroborated (Cross-source + Map corroborated): **{status_counts.get('Cross-source corroborated', 0) + status_counts.get('Map corroborated', 0)}** ({(status_counts.get('Cross-source corroborated', 0) + status_counts.get('Map corroborated', 0)) / total * 100.0:.2f}%)",
        f"- Provisional (`Probable`): **{status_counts.get('Probable', 0)}** ({status_counts.get('Probable', 0) / total * 100.0:.2f}%)",
        f"- Manual-review rate (`Conflict / outlier` + `Unverified`): **{len(manual_rows)} / {total} ({manual_rate:.2f}%)**",
        f"- Stratified QA audit sample generated: `outputs/qa_audit_sample_40.csv` ({len(qa_sample)} rows)",
        "",
        "## Breakdown by Governorate",
        "",
        "| Governorate | Cross-source | Map corroborated | Probable | Conflict / outlier | Unverified | Total |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for gov_name in sorted(gov_status_counts.keys()):
        g = gov_status_counts[gov_name]
        c1 = g.get("Cross-source corroborated", 0)
        c2 = g.get("Map corroborated", 0)
        c3 = g.get("Probable", 0)
        c4 = g.get("Conflict / outlier", 0)
        c5 = g.get("Unverified", 0)
        md.append(f"| {gov_name} | {c1} | {c2} | {c3} | {c4} | {c5} | {c1 + c2 + c3 + c4 + c5} |")

    with open(summary_md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("")
    print(f"wrote step 1 long table: {obs_long_csv} ({len(obs_long_rows)} rows)")
    print(f"wrote 27-col verified dataset: {verified_seven_steps_csv} ({len(final_rows)} rows, {len(exact_27_cols)} cols)")
    print(f"wrote manual review queue: {manual_queue_csv} ({len(manual_rows)} rows)")
    print(f"wrote qa audit sample: {qa_sample_csv} ({len(qa_sample)} rows)")
    print(f"wrote summary report: {summary_md_path}")
    print("status summary:")
    for st in status_order:
        c = status_counts.get(st, 0)
        print(f"  {st}: {c} ({c / total * 100.0:.2f}%)")


if __name__ == "__main__":
    run_seven_steps()
