import hashlib
import os
import subprocess

base_dir = os.path.dirname(os.path.abspath(__file__))
raw_dir = os.path.join(base_dir, "raw_inputs")
repo_dir = "/home/yousefmahmoudali/Desktop/GradII/repo_work"

targets = [
    ("0530425:facilities_sorted_by_governorate.csv", "raw_facilities_en.csv"),
    ("0530425:final_maternal_facilities_clean.csv", "raw_facilities_ar.csv"),
    (
        "origin/GIS-Features:Enhanced Dijkstra Algorithms/facilities_flagged.csv",
        "raw_gis_flags.csv",
    ),
]


def get_sha256(data):
    # return hex sha256 hash of bytes
    return hashlib.sha256(data).hexdigest()


def extract_all():
    # dump raw files from git commits into raw_inputs
    os.makedirs(raw_dir, exist_ok=True)
    manifest_lines = []

    for git_ref, out_name in targets:
        raw_bytes = subprocess.check_output(
            ["git", "-C", repo_dir, "show", git_ref]
        )
        out_path = os.path.join(raw_dir, out_name)
        with open(out_path, "wb") as f:
            f.write(raw_bytes)
        file_hash = get_sha256(raw_bytes)
        manifest_lines.append(f"{file_hash}  {out_name}  <-  {git_ref}")
        print(f"extracted {out_name} ({len(raw_bytes)} bytes) sha256={file_hash[:12]}")

    manifest_path = os.path.join(raw_dir, "sha256_manifest.txt")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write("\n".join(manifest_lines) + "\n")
    print(f"saved manifest to {manifest_path}")


if __name__ == "__main__":
    extract_all()
