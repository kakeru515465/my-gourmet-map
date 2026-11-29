import csv
from pathlib import Path
from PIL import Image, ExifTags

# 対象フォルダ一覧
TARGET_DIRS = [
    Path(r"C:\Users\hiu\Documents\Projects\my-gourmet-map\images\旭川市"),
    Path(r"C:\Users\hiu\Documents\Projects\my-gourmet-map\images\江別市"),
    Path(r"C:\Users\hiu\Documents\Projects\my-gourmet-map\images\札幌市"),
]

# 対象とする画像拡張子
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff"}

# Exifタグ名 -> ID の逆引き辞書
EXIF_TAG_MAP = {v: k for k, v in ExifTags.TAGS.items()}
GPS_TAG_ID = EXIF_TAG_MAP.get("GPSInfo", 34853)
GPS_SUBTAG_MAP = ExifTags.GPSTAGS


def _rational_to_float(val) -> float:
    """PillowのIFDRational / タプル / 数値 を float に変換"""
    if hasattr(val, "numerator") and hasattr(val, "denominator"):
        return float(val.numerator) / float(val.denominator) if val.denominator else 0.0
    if isinstance(val, tuple) and len(val) == 2:
        num, den = val
        return float(num) / float(den) if den else 0.0
    return float(val)


def _dms_to_decimal(dms, ref: str) -> float | None:
    """度分秒 (DMS) と方角 (N/S/E/W) を 10進緯度・経度に変換"""
    if not dms or len(dms) < 3 or not ref:
        return None
    deg = _rational_to_float(dms[0])
    minute = _rational_to_float(dms[1])
    sec = _rational_to_float(dms[2])
    decimal = deg + (minute / 60.0) + (sec / 3600.0)
    if ref.upper() in ("S", "W"):
        decimal = -decimal
    return round(decimal, 6)


def extract_gps(image_path: Path) -> tuple[bool, float | None, float | None, str]:
    """
    画像から緯度・経度を抽出する。
    戻り値: (has_gps, lat, lon, status_note)
    """
    try:
        with Image.open(image_path) as img:
            exif = img.getexif()
            if not exif:
                return False, None, None, "Exifなし"

            gps_info = exif.get_ifd(GPS_TAG_ID) if hasattr(exif, "get_ifd") else exif.get(GPS_TAG_ID)
            if not gps_info:
                return False, None, None, "GPSInfoなし"

            parsed_gps = {}
            for tag_id, value in gps_info.items():
                tag_name = GPS_SUBTAG_MAP.get(tag_id, str(tag_id))
                parsed_gps[tag_name] = value

            lat = _dms_to_decimal(parsed_gps.get("GPSLatitude"), parsed_gps.get("GPSLatitudeRef", ""))
            lon = _dms_to_decimal(parsed_gps.get("GPSLongitude"), parsed_gps.get("GPSLongitudeRef", ""))

            if lat is not None and lon is not None:
                return True, lat, lon, "OK"
            return False, None, None, "緯度経度データ不完全"

    except Exception as e:
        return False, None, None, f"読込エラー: {type(e).__name__}"


def main() -> None:
    rows = []
    total_count = 0
    gps_yes_count = 0
    gps_no_count = 0
    missing_dirs = []

    for base_dir in TARGET_DIRS:
        if not base_dir.exists():
            missing_dirs.append(str(base_dir))
            continue

        city_name = base_dir.name
        files = sorted(
            [p for p in base_dir.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
        )

        for file_path in files:
            total_count += 1
            has_gps, lat, lon, note = extract_gps(file_path)
            rel_path = file_path.relative_to(base_dir)
            if has_gps:
                gps_yes_count += 1
            else:
                gps_no_count += 1
                print(f"GPSなし: [{city_name}] {rel_path}")

            rows.append({
                "city": city_name,
                "filename": file_path.name,
                "relative_path": str(rel_path),
                "has_gps": "あり" if has_gps else "なし",
                "latitude": lat if lat is not None else "",
                "longitude": lon if lon is not None else "",
                "shop_identified_if_no_gps": "",  # GPSなしのうち店名特定済みなら "yes" / "1" などを記入
                "shop_name": "",
                "note": note,
            })

    output_csv = Path(__file__).resolve().parent / "gps_check_result.csv"
    fieldnames = [
        "city",
        "filename",
        "relative_path",
        "has_gps",
        "latitude",
        "longitude",
        "shop_identified_if_no_gps",
        "shop_name",
        "note",
    ]

    with output_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print("=== GPS確認集計 ===")
    print(f"対象ファイル総数：{total_count}枚")
    print(f"- GPSあり：{gps_yes_count}枚")
    print(f"- GPSなし：{gps_no_count}枚")
    print("- そのうち、店名が特定できているもの：〇枚（CSVの shop_identified_if_no_gps 列で確認・集計）")
    print(f"\n詳細CSVを出力しました: {output_csv}")

    if missing_dirs:
        print("\n[注意] 存在しなかったフォルダ:")
        for d in missing_dirs:
            print(f"  - {d}")


if __name__ == "__main__":
    main()