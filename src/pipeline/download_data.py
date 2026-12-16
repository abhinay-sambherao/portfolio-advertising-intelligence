"""Download Criteo Attribution dataset (Bronze Source A) and build secondary JSON/CSV sources."""

from __future__ import annotations

import json
import os
import random
from pathlib import Path

import duckdb
import pandas as pd
import requests

from .config import (
    BRONZE_DIR,
    CAMPAIGN_JSONL_FILE,
    CRITEO_RAW_FILE,
    CRITEO_URL,
    PLACEMENT_CSV_FILE,
)


def download_file(url: str, dest: Path, chunk_size: int = 4 * 1024 * 1024) -> Path:
    """Stream-download a remote file atomically to `dest` if not already present."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 100_000_000:
        print(f"[bronze] Using cached {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest

    tmp_path = dest.with_suffix(dest.suffix + ".part")
    print(f"[bronze] Downloading {url} -> {dest}")
    with requests.get(url, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        downloaded = 0
        next_report = 50 * 1024 * 1024
        with open(tmp_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=chunk_size):
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                if downloaded >= next_report:
                    pct = (100.0 * downloaded / total) if total else 0.0
                    print(
                        f"  ... {downloaded / 1e6:.1f} MB"
                        + (f" / {total / 1e6:.1f} MB ({pct:.1f}%)" if total else "")
                    )
                    next_report += 50 * 1024 * 1024
    os.replace(tmp_path, dest)
    print(f"[bronze] Download complete: {dest.stat().st_size / 1e6:.1f} MB")
    return dest


def generate_campaign_and_placement_sources(raw_tsv_gz: Path) -> None:
    """Create Source B (semi-structured JSONL campaign config) and Source C (placement taxonomy CSV).

    Uses real campaign IDs and cat1 values observed in Source A, deliberately leaving ~2% of
    campaigns unmapped in Source B so Silver-layer join-key coverage & fallback rules are tested.
    """
    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()

    campaigns = con.execute(
        f"""
        SELECT
            campaign::BIGINT AS campaign_id,
            COUNT(*) AS raw_impressions,
            SUM(cost) AS raw_cost,
            SUM(attribution) AS raw_attributions
        FROM read_csv(
            '{raw_tsv_gz.as_posix()}',
            delim='\\t',
            header=true,
            compression='gzip',
            auto_detect=true
        )
        GROUP BY 1
        ORDER BY raw_impressions DESC
        """
    ).fetchall()

    cat1_values = [
        r[0]
        for r in con.execute(
            f"""
            SELECT DISTINCT cat1::BIGINT AS cat1
            FROM read_csv(
                '{raw_tsv_gz.as_posix()}',
                delim='\\t',
                header=true,
                compression='gzip',
                auto_detect=true
            )
            ORDER BY 1
            """
        ).fetchall()
    ]
    con.close()

    rng = random.Random(42)
    verticals = ["E-Commerce", "Travel", "Fintech", "SaaS", "Consumer Electronics"]
    channels = ["Programmatic Display", "Retargeting", "Native Feed", "Video Companion"]
    objectives = ["ROAS_Max", "CPA_Target", "Incremental_Reach"]
    regions = ["DACH", "UK_IE", "FR_BENELUX", "NORDICS", "US_EAST"]

    # Leave the smallest ~2.5% of campaigns unmapped to simulate realistic ERP/ad-server drift
    mapped_count = max(1, int(len(campaigns) * 0.975))
    records = []
    for idx, (cid, imps, cost, attr) in enumerate(campaigns[:mapped_count]):
        avg_cpa = round(float(cost) / max(1, int(attr)), 6)
        tier = "Tier-1 Core" if idx < 50 else ("Tier-2 Growth" if idx < 250 else "Tier-3 Long-Tail")
        records.append(
            {
                "campaign_id": int(cid),
                "campaign_name": f"CMP_{int(cid)}",
                "meta": {
                    "vertical": verticals[int(cid) % len(verticals)],
                    "channel": channels[(int(cid) // 3) % len(channels)],
                    "region": regions[(int(cid) // 7) % len(regions)],
                },
                "bidding_policy": {
                    "objective": objectives[int(cid) % len(objectives)],
                    "target_cpa": round(max(0.001, avg_cpa * rng.uniform(0.85, 1.15)), 6),
                    "daily_budget_cap": round(max(1.0, float(cost) / 30.0 * rng.uniform(1.05, 1.30)), 4),
                    "tier": tier,
                },
                "is_active": True,
            }
        )

    # Inject 2 duplicate / malformed rows in JSONL to verify Silver deduplication & validation
    if records:
        dup = dict(records[0])
        records.append(dup)
        records.append(
            {
                "campaign_id": None,
                "campaign_name": "CORRUPT_ENTRY",
                "meta": {"vertical": "Unknown"},
                "bidding_policy": {"target_cpa": -5.0},
                "is_active": False,
            }
        )

    with open(CAMPAIGN_JSONL_FILE, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    print(f"[bronze] Wrote {len(records)} JSONL rows -> {CAMPAIGN_JSONL_FILE.name}")

    placement_envs = ["Web Desktop", "Mobile Web", "In-App Banner", "Connected TV", "Email Newsletter"]
    placement_rows = [
        {
            "cat1_id": int(c1),
            "placement_group": placement_envs[i % len(placement_envs)],
            "inventory_quality": "Premium" if i % 3 == 0 else ("Standard" if i % 3 == 1 else "Long-Tail"),
        }
        for i, c1 in enumerate(cat1_values)
    ]
    pd.DataFrame(placement_rows).to_csv(PLACEMENT_CSV_FILE, index=False)
    print(f"[bronze] Wrote {len(placement_rows)} placement rows -> {PLACEMENT_CSV_FILE.name}")


def main() -> None:
    raw = download_file(CRITEO_URL, CRITEO_RAW_FILE)
    if not CAMPAIGN_JSONL_FILE.exists() or not PLACEMENT_CSV_FILE.exists():
        generate_campaign_and_placement_sources(raw)
    else:
        print("[bronze] Campaign JSONL and placement CSV already exist.")


if __name__ == "__main__":
    main()
