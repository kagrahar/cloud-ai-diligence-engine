"""Build a verified public AWS price snapshot from the official AWS Price List bulk files.

Streams the public offer files (no credentials) from an allowlisted host and keeps only the rows the
R2 cost model needs: EBS gp3/io2 storage, provisioned IOPS/throughput, snapshot storage, selected EC2
instance families (Linux, shared tenancy, on-demand and standard reserved), and data transfer out
(internet, inter-region and intra-region/cross-AZ).
The full files are never written to disk; a SHA-256 of each streamed file is recorded.

These are public LIST prices, not quotes, and exclude taxes, private pricing and credits.

Usage:
    python scripts/refresh_aws_pricing.py --regions us-east-1 us-west-2 eu-west-1
    python scripts/refresh_aws_pricing.py --regions us-east-1 --data-transfer-only
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ALLOWED_HOSTS = frozenset({"pricing.us-east-1.amazonaws.com"})
BASE = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws"
INSTANCE_FAMILIES = ("m6i", "m7i", "r6i", "r7i", "c6i", "c7i", "g5", "g6", "g6e")
EBS_VOLUMES = ("gp3", "io2")
USER_AGENT = "CloudDiligence-PricingSnapshot/1.0"


class _HashingReader(io.RawIOBase):
    def __init__(self, raw):
        self.raw, self.sha256, self.bytes = raw, hashlib.sha256(), 0

    def readable(self):
        return True

    def readinto(self, buffer):
        chunk = self.raw.read(len(buffer))
        self.sha256.update(chunk)
        self.bytes += len(chunk)
        buffer[: len(chunk)] = chunk
        return len(chunk)


def _open(url: str, timeout: int = 120):
    if urlparse(url).hostname not in ALLOWED_HOSTS:
        raise PermissionError(f"Host not allowlisted: {url}")
    return urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)


def _keep_ec2_row(row: dict) -> str | None:
    family = row.get("Product Family", "")
    volume = row.get("Volume API Name", "")
    if family in {"Storage", "System Operation", "Provisioned Throughput"} and volume in EBS_VOLUMES:
        return "ebs"
    if family == "Storage Snapshot" and row.get("usageType", "").endswith("EBS:SnapshotUsage"):
        return "ebs_snapshot"
    if family == "Compute Instance" and row.get("Instance Type", "").split(".")[0] in INSTANCE_FAMILIES:
        if (row.get("Tenancy") == "Shared" and row.get("Operating System") == "Linux"
                and row.get("Pre Installed S/W") == "NA" and row.get("License Model") == "No License required"
                and row.get("CapacityStatus") == "Used"
                and (row.get("TermType") == "OnDemand" or row.get("OfferingClass") == "standard")):
            return "ec2"
    return None


EC2_FIELDS = ("SKU", "TermType", "PriceDescription", "EffectiveDate", "StartingRange", "EndingRange", "Unit",
              "PricePerUnit", "Currency", "LeaseContractLength", "PurchaseOption", "OfferingClass",
              "Product Family", "Region Code", "Instance Type", "Instance Family", "vCPU", "Memory", "GPU",
              "GPU Memory", "Network Performance", "Dedicated EBS Throughput", "Processor Architecture",
              "Volume API Name", "Volume Type", "Max IOPS/volume", "Max throughput/volume", "usageType", "operation")


def snapshot_ec2(region: str) -> dict:
    url = f"{BASE}/AmazonEC2/current/{region}/index.csv"
    rows = {"ec2": [], "ebs": [], "ebs_snapshot": []}
    with _open(url) as response:
        last_modified = response.headers.get("Last-Modified")
        hashing = _HashingReader(response)
        text = io.TextIOWrapper(io.BufferedReader(hashing, buffer_size=1 << 20), encoding="utf-8", newline="")
        metadata = {}
        for line in text:
            if line.startswith('"SKU"'):
                header = next(csv.reader([line]))
                break
            parts = next(csv.reader([line]))
            if len(parts) == 2:
                metadata[parts[0]] = parts[1]
        for values in csv.reader(text):
            row = dict(zip(header, values))
            kind = _keep_ec2_row(row)
            if kind:
                rows[kind].append({field: row.get(field, "") for field in EC2_FIELDS if row.get(field, "") != ""})
    return {
        "source_url": url,
        "last_modified": last_modified,
        "offer_metadata": metadata,
        "sha256": hashing.sha256.hexdigest(),
        "bytes": hashing.bytes,
        "row_counts": {kind: len(items) for kind, items in rows.items()},
        "rows": rows,
    }


def snapshot_data_transfer(region: str) -> dict:
    url = f"{BASE}/AWSDataTransfer/current/{region}/index.json"
    with _open(url) as response:
        last_modified = response.headers.get("Last-Modified")
        body = response.read()
    offer = json.loads(body)
    kept = []
    for sku, product in offer.get("products", {}).items():
        attributes = product.get("attributes", {})
        if attributes.get("fromRegionCode") != region:
            continue
        if attributes.get("transferType") not in {"AWS Outbound", "InterRegion Outbound", "IntraRegion"}:
            continue
        for term in offer.get("terms", {}).get("OnDemand", {}).get(sku, {}).values():
            for dimension in term.get("priceDimensions", {}).values():
                kept.append({
                    "SKU": sku,
                    "transferType": attributes.get("transferType"),
                    "toLocation": attributes.get("toLocation"),
                    "toRegionCode": attributes.get("toRegionCode"),
                    "usageType": attributes.get("usagetype"),
                    "description": dimension.get("description"),
                    "beginRange": dimension.get("beginRange"),
                    "endRange": dimension.get("endRange"),
                    "unit": dimension.get("unit"),
                    "pricePerUnit_USD": dimension.get("pricePerUnit", {}).get("USD"),
                    "effectiveDate": term.get("effectiveDate"),
                })
    return {
        "source_url": url,
        "last_modified": last_modified,
        "publication_date": offer.get("publicationDate"),
        "version": offer.get("version"),
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
        "row_count": len(kept),
        "rows": kept,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--regions", nargs="+", default=["us-east-1"])
    parser.add_argument("--output", default="data/pricing/aws-public-price-snapshot.json")
    parser.add_argument("--data-transfer-only", action="store_true",
                        help="refresh only the data-transfer section of regions already in the snapshot")
    args = parser.parse_args()

    output = Path(args.output)
    snapshot = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {"regions": {}}
    snapshot.update({
        "basis": "verified_public",
        "label": "VERIFIED PUBLIC AWS PRICE LIST SNAPSHOT - list prices, not a quote; excludes tax, private pricing and credits",
        "provider": "AWS",
        "currency": "USD",
        "source": "AWS Price List bulk API (public offer files)",
        "instance_families": list(INSTANCE_FAMILIES),
        "ebs_volumes": list(EBS_VOLUMES),
    })
    for region in args.regions:
        started = datetime.now(timezone.utc)
        if args.data_transfer_only:
            if region not in snapshot["regions"]:
                raise SystemExit(f"{region} has no EC2 section yet; run without --data-transfer-only first")
            transfer = snapshot_data_transfer(region)
            print(f"[{region}] data transfer rows kept: {transfer['row_count']}", flush=True)
            snapshot["regions"][region]["data_transfer"] = transfer
            snapshot["regions"][region]["data_transfer_retrieved_utc"] = started.isoformat()
            output.write_text(json.dumps(snapshot, indent=1), encoding="utf-8")
            continue
        print(f"[{region}] streaming EC2/EBS offer file ...", flush=True)
        ec2 = snapshot_ec2(region)
        print(f"[{region}] {ec2['bytes'] / 1e6:.0f} MB streamed, kept {ec2['row_counts']}", flush=True)
        transfer = snapshot_data_transfer(region)
        print(f"[{region}] data transfer rows kept: {transfer['row_count']}", flush=True)
        snapshot["regions"][region] = {
            "retrieved_utc": started.isoformat(),
            "retrieval_date": date.today().isoformat(),
            "ec2": ec2,
            "data_transfer": transfer,
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(snapshot, indent=1), encoding="utf-8")
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
