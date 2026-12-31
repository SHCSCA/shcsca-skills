#!/usr/bin/env python3
"""Validate and upsert daily observations without replacing a newer reading."""
import argparse
from contextlib import contextmanager, nullcontext
from datetime import date
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

if __package__:
    from .validate_snapshot import validated_snapshot
    from .review_history import process
    from .workbench_data import parse_timestamp, load_json
else:
    from validate_snapshot import validated_snapshot
    from review_history import process
    from workbench_data import parse_timestamp, load_json


# Keep the original ledger fields. Missing readings stay null, including booleans.
PRODUCT_FIELDS = (
    "brand", "effectivePrice", "buyboxNow", "primeNow", "hasBuyBox", "seller",
    "stockQty", "stockLimit", "isLimitCapped", "delivery", "latestRank", "star",
    "reviews", "salesTier", "actionCode", "liveCheckedAt", "highPrice",
    "offerNow", "couponNow", "couponNote", "dealNote", "fulfillment",
    "otherOfferSameSeller", "otherOfferFba", "otherOfferPrice", "otherOfferSeller",
    "otherOfferFulfilledBy", "otherOfferCheckedAt", "highPriceNote", "conditionalPrice",
    "promotionCondition", "brandPromotionPct", "latestBsr", "parentAsin", "variantCount",
)


def _unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"duplicate JSON field {name!r}")
        result[name] = value
    return result


def _reject_number(value):
    raise ValueError(f"invalid JSON number {value}")


def _key(record):
    # The original US-only ledger has no marketplace column.
    market = record.get("marketplace", "US")
    asin = record.get("asin")
    day = record.get("date")
    if not all(isinstance(v, str) and v.strip() for v in (market, asin, day)):
        raise ValueError("missing or invalid marketplace, ASIN or date")
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError(f"expected YYYY-MM-DD, got {day!r}")
    return day, market.strip().upper(), asin.strip().upper()


def _reading_order(record):
    raw = record.get("liveCheckedAt") or record.get("recordedAt") or record.get("generatedAt")
    reference = date.fromisoformat(record["date"])
    observed = parse_timestamp(raw, reference)
    if not record.get("liveCheckedAt"):
        source_times = [parse_timestamp(f.get("time"), reference) for f in (record.get("freshness") or [])
                        if isinstance(f, dict) and f.get("level") == "live"]
        observed = max(filter(None, source_times), default=observed)
    generated = parse_timestamp(record.get("generatedAt") or raw, reference)
    if observed is None or generated is None:
        raise ValueError(f"cannot order readings for {_key(record)} at {raw!r}")
    # Reports can reuse the same live reading, with later metadata and source times.
    return observed, generated


def _prepare_rows(data, date_override):
    snapshot, errors, _ = validated_snapshot(data)
    if errors:
        raise ValueError("snapshot validation failed:\n" + "\n".join(errors))
    pending = {}
    for ds in snapshot["datasets"]:
        day = ds["asOfDate"]
        if date_override is not None and day != date_override:
            raise ValueError(f"--date {date_override!r} conflicts with {ds['id']} asOfDate {day}")
        for product in ds["products"]:
            row = {
                "date": day,
                "marketplace": ds["marketplace"],
                "currency": ds["currency"],
                "recordedAt": product.get("liveCheckedAt") or snapshot["generatedAt"],
                "generatedAt": snapshot["generatedAt"],
                "freshness": ds["freshness"],
                "datasetId": ds["id"],
                "asin": product["asin"],
                **{field: product.get(field) for field in PRODUCT_FIELDS},
            }
            key = _key(row)
            row["marketplace"], row["asin"] = key[1:]
            _reading_order(row)
            if key in pending:
                raise ValueError(f"ambiguous duplicate observation across datasets: {key}")
            pending[key] = row
    return snapshot, pending


@contextmanager
def _ledger_lock(path):
    # Lock a stable sibling, not the inode replaced by os.replace. The OS releases
    # the lock on close or process death. Deleting the lock file can split waiters.
    with path.with_name(path.name + ".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _encode(row):
    return json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n"


def _merge(source, output, pending, result):
    """Stream unrelated lines unchanged, even when they have custom fields or CRLF."""
    seen = set()
    needs_newline = False
    for index, line in enumerate(source, start=1):
        if index == 1 and line.startswith("\ufeff"):
            output.write("\ufeff")
            line = line[1:]
        if line.strip():
            try:
                old = json.loads(line, object_pairs_hook=_unique_fields, parse_constant=_reject_number)
                if not isinstance(old, dict):
                    raise ValueError("expected a JSON object")
                key = _key(old)
                if key in seen:
                    raise ValueError(f"duplicate ledger key {key}")
                seen.add(key)
                new = pending.pop(key, None)
                if new is not None:
                    if _reading_order(new) < _reading_order(old):
                        result["stale"] += 1
                    elif all(k in old and type(old[k]) is type(v) and old[k] == v
                             for k, v in new.items()):
                        result["unchanged"] += 1
                    else:
                        old.update(new)  # Preserve unrecognized columns from previous versions.
                        line = _encode(old)
                        result["upserted"] += 1
            except ValueError as exc:
                raise ValueError(f"ledger line {index}: {exc}") from exc
        output.write(line)
        needs_newline = bool(line) and not line.endswith(("\r", "\n"))
    if needs_newline and pending:
        output.write("\n")
    for key in sorted(pending):
        output.write(_encode(pending[key]))
    result["upserted"] += len(pending)
    result["total"] = len(seen) + len(pending)


def append_history(data, ledger, date_override=None):
    """Validate before making directories. Commit the full batch or leave the file intact."""
    snapshot, pending = _prepare_rows(data, date_override)
    result = {"dates": sorted({k[0] for k in pending}), "upserted": 0,
              "unchanged": 0, "stale": 0, "total": 0}
    path = Path(ledger).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _ledger_lock(path):
        process(snapshot, path, writing=True, pending=pending)
        temp = NamedTemporaryFile(mode="w", encoding="utf-8", newline="", delete=False,
                                  dir=path.parent, prefix=path.name + ".", suffix=".tmp")
        try:
            with temp as output:
                with (path.open(encoding="utf-8", newline="") if path.exists()
                      else nullcontext(())) as source:
                    _merge(source, output, pending, result)
                if result["upserted"]:
                    output.flush()
                    os.fsync(output.fileno())
            if result["upserted"]:
                os.replace(temp.name, path)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return result


def main():
    parser = argparse.ArgumentParser(description="Append competitor observations to JSONL history")
    parser.add_argument("--input", required=True, help="Path to snapshot.json")
    parser.add_argument("--ledger", required=True, help="Path to daily_snapshots.jsonl")
    parser.add_argument("--date", help="Expected YYYY-MM-DD, must agree with each dataset asOfDate")
    args = parser.parse_args()
    try:
        if Path(args.input).resolve() == Path(args.ledger).resolve():
            raise ValueError("--input and --ledger must use different files")
        data = load_json(args.input)
        result = append_history(data, args.ledger, args.date)
    except (OSError, ValueError) as exc:
        print(f"Ledger not updated: {exc}", file=sys.stderr)
        return 1
    print(f"Ledger updated: {args.ledger} (upserted {result['upserted']} records for "
          f"{', '.join(result['dates'])}, unchanged {result['unchanged']}, "
          f"skipped older {result['stale']}, total {result['total']} records).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
