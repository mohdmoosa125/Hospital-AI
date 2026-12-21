"""Crawl remaining Madhya Pradesh NIC district hospital directories politely."""

from __future__ import annotations

import pathlib

from Scraper.downloader import DownloadManager

REMAINING_MP_DISTRICTS: list[tuple[str, str]] = [
    ("Indore", "https://indore.nic.in/en/public-utility-category/hospitals-2/"),
    ("Indore", "https://indore.nic.in/en/public-utilities/"),
    ("Agar Malwa", "https://agarmalwa.nic.in/en/public-utility-category/hospitals/"),
    ("Alirajpur", "https://alirajpur.nic.in/en/public-utility-category/hospitals/"),
    ("Anuppur", "https://anuppur.nic.in/en/public-utility-category/hospitals/"),
    ("Ashoknagar", "https://ashoknagar.nic.in/en/public-utility-category/hospitals/"),
    ("Balaghat", "https://balaghat.nic.in/en/public-utility-category/hospitals/"),
    ("Barwani", "https://barwani.nic.in/en/public-utility-category/hospitals/"),
    ("Burhanpur", "https://burhanpur.nic.in/en/public-utility-category/hospitals/"),
    ("Chhatarpur", "https://chhatarpur.nic.in/en/public-utility-category/hospitals/"),
    ("Dindori", "https://dindori.nic.in/en/public-utility-category/hospitals/"),
    ("Harda", "https://harda.nic.in/en/public-utility-category/hospitals/"),
    ("Jhabua", "https://jhabua.nic.in/en/public-utility-category/hospitals/"),
    ("Maihar", "https://maihar.nic.in/en/public-utility-category/hospitals/"),
    ("Mandla", "https://mandla.nic.in/en/public-utility-category/hospitals/"),
    ("Mauganj", "https://mauganj.nic.in/en/public-utility-category/hospitals/"),
    ("Narsinghpur", "https://narsinghpur.nic.in/en/public-utility-category/hospitals/"),
    ("Niwari", "https://niwari.nic.in/en/public-utility-category/hospitals/"),
    ("Pandhurna", "https://pandhurna.nic.in/en/public-utility-category/hospitals/"),
    ("Panna", "https://panna.nic.in/en/public-utility-category/hospitals/"),
    ("Rajgarh", "https://rajgarh.nic.in/en/public-utility-category/hospitals/"),
    ("Seoni", "https://seoni.nic.in/en/public-utility-category/hospitals/"),
    ("Sheopur", "https://sheopur.nic.in/en/public-utility-category/hospitals/"),
    ("Sidhi", "https://sidhi.nic.in/en/public-utility-category/hospitals/"),
    ("Singrauli", "https://singrauli.nic.in/en/public-utility-category/hospitals/"),
    ("Tikamgarh", "https://tikamgarh.nic.in/en/public-utility-category/hospitals/"),
    ("Umaria", "https://umaria.nic.in/en/public-utility-category/hospitals/"),
]


def main() -> None:
    dm = DownloadManager(pathlib.Path("Scraper/raw_data"), request_delay=0.4, timeout=10, max_retries=1)
    ok: list[str] = []
    for dist, url in REMAINING_MP_DISTRICTS:
        slug = dist.lower().replace(" ", "-")
        res = dm.download(
            url,
            source_meta={
                "source_id": f"nic-{slug}",
                "source_name": f"{dist} District Hospital Directory (NIC)",
                "organization": f"District Administration {dist} (NIC)",
                "category": "hospitals",
                "source_url": url,
                "state": "Madhya Pradesh",
                "city": dist,
                "language": "en",
                "license_status": "public_government",
                "authority_score": 0.95,
            },
        )
        print(f"{dist}: {res.status} ({res.http_status})")
        if res.status in ("downloaded", "skipped_duplicate"):
            ok.append(dist)
    print(f"TOTAL_OK: {len(set(ok))} unique districts")


if __name__ == "__main__":
    main()
