"""python sentinel1_flood.py before.tif after.tif
ใช้ภาพ VV หน่วย dB ที่ผ่าน calibration + terrain correction แล้ว ขนาดและกริดเดียวกัน"""
import sys

import numpy as np
import rasterio
from scipy.ndimage import median_filter


def detect(before, after, water_db=-17.0, drop_db=3.0):
    water = (after < water_db) & ((before - after) > drop_db)  # น้ำใหม่ = มืดลงชัดเจน
    return water.astype("uint8")


def main(before_path, after_path, out="flood_mask.tif"):
    with rasterio.open(before_path) as b, rasterio.open(after_path) as a:
        if (b.shape, b.transform, b.crs) != (a.shape, a.transform, a.crs):
            raise SystemExit("ภาพทั้งสองต้องมีกริดเดียวกัน")
        mask = detect(median_filter(b.read(1), 5), median_filter(a.read(1), 5))
        profile = a.profile
    profile.update(dtype="uint8", count=1, nodata=None)
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(mask, 1)
    print("พิกเซลที่สงสัยว่าท่วม:", int(mask.sum()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])