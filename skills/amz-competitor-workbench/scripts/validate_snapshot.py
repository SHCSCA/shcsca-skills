#!/usr/bin/env python3
"""Validate an Amazon Competitor Workbench report before writing history or HTML."""
import argparse
from pathlib import Path
import re
import sys

if __package__:
    from . import workbench_data as model
    from .workbench_images import resolve_images
    from .review_history import validate_forecasts
    from . import operations
else:
    import workbench_data as model
    from workbench_images import resolve_images
    from review_history import validate_forecasts
    import operations

VALID_ACTIONS = set(model.ACTIONS)
FORBIDDEN_JARGON = ("待核", "快照", "观测窗口", "数据不足", "待观察")
ASIN = re.compile(r"[A-Z0-9]{10}")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _scan(value, path, errors):
    if isinstance(value, str):
        for word in FORBIDDEN_JARGON:
            if word in value:
                errors.append(f'{path}: Forbidden jargon "{word}".')
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _scan(item, f"{path}[{i}]", errors)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key not in ("image", "link"):
                _scan(item, f"{path}.{key}", errors)
    elif isinstance(value, (float, int)) and not isinstance(value, bool) and not model.number(value):
        errors.append(f"{path}: Expected a finite number.")


def _list(record, key, path, errors, required=False):
    value = record.get(key)
    if not isinstance(value, list) or (required and not value):
        errors.append(f"{path}.{key}: Expected {'a non-empty' if required else 'a'} list.")
        return []
    if any(not isinstance(item, dict) for item in value):
        errors.append(f"{path}.{key}: Expected a list of objects.")
    return model.objects(value)


def _numbers(record, path, errors, keys, minimum=0, integer=False, maximum=None):
    for key in keys.split():
        n = record.get(key)
        if n is None:
            continue
        if (not model.number(n) or n < minimum or (integer and type(n) is not int)
                or (maximum is not None and n > maximum)):
            errors.append(f"{path}.{key}: Invalid numeric value, use null if unknown.")


def _date(value, path, errors):
    parsed = model.parse_date(value)
    if not parsed or parsed.isoformat() != value:
        errors.append(f"{path}: Expected a valid YYYY-MM-DD date.")
    return parsed


def _time(value, path, errors, generated, reference=None, default_zone=None):
    stamp = model.parse_timestamp(value, reference, default_zone)
    if not stamp:
        errors.append(f"{path}: Expected date and time with time zone.")
    elif generated and stamp > generated:
        errors.append(f"{path}: Time is later than generatedAt.")
    return stamp


def _sources(ds, products, path, errors, as_of, generated):
    levels = set()
    cutoff = None
    for i, entry in enumerate(_list(ds, "freshness", path, errors, True)):
        label = f"{path}.freshness[{i}]"
        level = entry.get("level")
        for key in ("source", "label", "time", "level"):
            if not _text(entry.get(key)):
                errors.append(f"{label}.{key}: Required source metadata.")
        if level not in ("live", "hourly", "daily"):
            errors.append(f"{label}.level: Expected live, hourly or daily.")
            continue
        levels.add(level)
        if level == "daily":
            cutoff = model.daily_source_date(entry.get("time"), as_of)
            if not cutoff or (as_of and cutoff > as_of):
                errors.append(f"{label}.time: Expected a published daily score date no later than asOfDate.")
        else:
            stamp = _time(entry.get("time"), label + ".time", errors, generated, as_of)
            if stamp and generated and level == "live" and as_of not in (stamp.date(), stamp.astimezone(generated.tzinfo).date()):
                errors.append(f"{label}.time: Live source must cover asOfDate.")
    needed = {"live"}
    if any(p.get("hourlyAdCompare") or p.get("latestSpOrHourPT") or any(
        any(k.get(field) is not None for field in ("hourlyDate", "latestOrRank", "latestSpRank",
            "hourlySampleCount", "hourlySpCount", "hourlyOrMedian", "hourlySpMedian"))
        for k in model.objects(p.get("keywords"))) for p in products):
        needed.add("hourly")
    if any(p.get("scoreThrough") or any(
            any(k.get(f) is not None for f in ("curr7Org", "curr7Ad", "total7", "prev7Org", "prev7Ad"))
            for k in model.objects(p.get("keywords"))) or any(d.get("org") is not None or d.get("ad") is not None
           for d in model.objects(p.get("daily"))) for p in products):
        needed.add("daily")
    for level in sorted(needed - levels):
        errors.append(f"{path}.freshness: Missing {level} source and timestamp.")
    return cutoff


def _observations(record, path, errors, buybox="buybox", flag="hasBuyBox"):
    _numbers(record, path, errors, "stockQty reviews sellers", integer=True)
    _numbers(record, path, errors, "stockLimit latestRank latestBsr rank bsr", 1, integer=True)
    _numbers(record, path, errors, "conditionalPrice otherOfferPrice", 0)
    _numbers(record, path, errors, "brandPromotionPct", 0, maximum=100)
    _numbers(record, path, errors, "variantCount", 1, integer=True)
    _numbers(record, path, errors, "star", 0, maximum=5)
    _numbers(record, path, errors, "effectivePrice buyboxNow offerNow primeNow price prime buybox", 0.000001)
    for key in ("hasBuyBox", "hasBB", "highPrice", "hasHighPrice", "isLimitCapped",
                "otherOfferSameSeller", "otherOfferFba"):
        if record.get(key) is not None and type(record[key]) is not bool:
            errors.append(f"{path}.{key}: Expected true, false, or null.")
    if (record.get("highPrice") is not None and record.get("hasHighPrice") is not None
            and record["highPrice"] != record["hasHighPrice"]):
        errors.append(f"{path}: highPrice and hasHighPrice disagree.")
    if record.get(flag) is False and record.get(buybox) is not None:
        errors.append(f"{path}.{buybox}: Price conflicts with {flag}=false.")
    qty, limit, capped = record.get("stockQty"), record.get("stockLimit"), record.get("isLimitCapped")
    same = qty is not None and limit is not None and qty == limit
    if (same and capped is not True) or (not same and capped is True):
        errors.append(f"{path}.isLimitCapped: Must be true exactly when stockQty == stockLimit and both are known.")


def _daily(product, path, errors, generated, as_of, cutoff):
    through = product.get("scoreThrough")
    if through is not None:
        through = _date(through, path + ".scoreThrough", errors)
        if through and ((as_of and through > as_of) or (cutoff and through > cutoff)):
            errors.append(f"{path}.scoreThrough: Later than source date or asOfDate.")
    seen = set()
    for i, row in enumerate(_list(product, "daily", path, errors)):
        label = f"{path}.daily[{i}]"
        _observations(row, label, errors)
        if row.get("asin") and row["asin"] != product.get("asin"):
            errors.append(f"{label}.asin: This row belongs to another ASIN.")
        _numbers(row, label, errors, "org ad")
        date = _date(row.get("date"), label + ".date", errors)
        if not date:
            continue
        if date in seen or (as_of and date > as_of):
            errors.append(f"{label}.date: Duplicate or future daily date.")
        seen.add(date)
        if through and date > through and (row["org"] is not None or row["ad"] is not None):
            errors.append(f"{label}: org/ad after scoreThrough must be null, including unpublished zeroes.")
        if date != as_of:
            continue
        if row.get("time") is not None:
            stamp = _time(row["time"], label + ".time", errors, generated, as_of)
            if stamp and generated and as_of not in (stamp.date(), stamp.astimezone(generated.tzinfo).date()):
                errors.append(f"{label}.time: Expected the live observation date.")
        fields = {"latestRank": "rank", "latestBsr": "bsr", "buyboxNow": "buybox",
                  "primeNow": "prime", "effectivePrice": "price", "offerNow": "offerNow"}
        for key in ("star", "reviews", "stockQty", "stockLimit", "isLimitCapped", "seller",
                    "hasBuyBox", "highPrice", "delivery", "couponNow"):
            fields[key] = key
        for top, day in fields.items():
            if top in product and day in row and product[top] != row[day]:
                errors.append(f"{label}.{day}: Conflicts with live {top}.")
        if product.get("salesTier") is not None and row.get("salesTier") is not None:
            if str(product["salesTier"]).rstrip("+") != str(row["salesTier"]).rstrip("+"):
                errors.append(f"{label}.salesTier: Conflicts with live salesTier.")


def _keyword(k, path, errors, generated, as_of):
    _numbers(k, path, errors, "prev7OrRank curr7OrRank prev7SpRank curr7SpRank", 1)
    if not _text(k.get("keyword")):
        errors.append(f"{path}.keyword: Required.")
    _numbers(k, path, errors, "latestOrRank latestSpRank", 1, integer=True)
    # P2-2 must come from the actual position, never inferred from a fixed page size.
    for prefix in ("latestOr", "latestSp", "prev7Or", "curr7Or", "prev7Sp", "curr7Sp"):
        page, position = k.get(prefix+"Page"), k.get(prefix+"Position")
        if page is None and position is None:
            continue
        if not all(type(x) is int and x > 0 for x in (page, position, k.get(prefix+"Rank"))):
            errors.append(f"{path}.{prefix}: 请同时核对实际页码、页内位置和同一次的总名次。")
    _numbers(k, path, errors, "hourlyOrMedian hourlySpMedian", 1)
    _numbers(k, path, errors, "hourlySampleCount hourlySpCount hourlyOrCount", integer=True)
    _numbers(k, path, errors, "prev7Org curr7Org prev7Ad curr7Ad total7")
    if all(model.number(k.get(t)) for t in ("curr7Org", "curr7Ad", "total7")):
        if abs(k["total7"] - k["curr7Org"] - k["curr7Ad"]) > 0.011:
            errors.append(f"{path}.total7: Expected the sum of organic and advertising scores.")
    if k.get("hourlyDate") is not None:
        date = _date(k["hourlyDate"], path + ".hourlyDate", errors)
        if date and as_of and date > as_of:
            errors.append(f"{path}.hourlyDate: Future sampling date.")
    for prefix in ("Or", "Sp"):
        count = k.get(f"hourly{prefix}Count")
        n = k.get("hourlySampleCount")
        if model.number(count) and model.number(n) and count > n:
            errors.append(f"{path}.hourly{prefix}Count: Cannot exceed hourlySampleCount.")
        if (n == 0 or count == 0) and k.get(f"hourly{prefix}Median") is not None:
            errors.append(f"{path}.hourly{prefix}Median: No observations for a median.")
        updated = prefix.lower() + "Updated"
        captured = prefix.lower() + "CapturedAt"
        legacy = f"latest{prefix}TimePT"
        rank = k.get(f"latest{prefix}Rank")
        raw = k.get(captured) or k.get(legacy)
        precise = _time(raw, path + "." + captured, errors, generated, as_of) if raw else None
        if rank is not None:
            stamp = _time(k.get(updated), path + "." + updated, errors, generated, as_of)
            if precise and stamp:
                unit = 3600 if "时" in k[updated] and ":" not in k[updated] else 60
                if int(stamp.timestamp() // unit) != int(precise.timestamp() // unit):
                    errors.append(f"{path}.{updated}: Disagrees with {captured}.")


def _hourly(product, path, errors, generated, as_of):
    for i, point in enumerate(_list(product, "hourlyBuyBox", path, errors)):
        label = f"{path}.hourlyBuyBox[{i}]"
        _observations(point, label, errors, flag="hasBB")
        if not any(k in point for k in ('price', 'buybox', 'hasBB', 'highPrice', 'hasBuyBox')):
            errors.append(f"{label}: Supply a price, a purchase status or a high-price observation.")
        key = "capturedAt" if point.get("capturedAt") else "label"
        zone = generated.tzinfo if generated and key == "label" else None
        _time(point.get(key), label + "." + key, errors, generated, as_of, zone)
        if point.get("asin") and point["asin"] != product.get("asin"):
            errors.append(f"{label}.asin: This point belongs to another ASIN.")
        if not _text(point.get("source")):
            errors.append(f"{label}.source: Required.")
    if product.get("latestSpOrHourPT") is not None:
        _time(product["latestSpOrHourPT"], path + ".latestSpOrHourPT", errors, generated, as_of)
    terms = set()
    for i, k in enumerate(_list(product, "keywords", path, errors)):
        term = " ".join(str(k.get("keyword") or "").split()).casefold()
        if k.get("asin") and k["asin"] != product.get("asin"):
            errors.append(f"{path}.keywords[{i}].asin: This word belongs to another ASIN.")
        if term in terms:
            errors.append(f"{path}.keywords[{i}]: Duplicate keyword.")
        terms.add(term)
        _keyword(k, f"{path}.keywords[{i}]", errors, generated, as_of)
    h = product.get("hourlyAdCompare")
    if h is None:
        return
    label = path + ".hourlyAdCompare"
    if not isinstance(h, dict) or not _text(h.get("keyword")):
        errors.append(f"{label}: Expected an object with keyword.")
        return
    a = _date(h.get("previousDate"), label + ".previousDate", errors)
    b = _date(h.get("currentDate"), label + ".currentDate", errors)
    if a and b and (a >= b or (as_of and b > as_of)):
        errors.append(f"{label}: Expected previousDate < currentDate <= asOfDate.")
    _numbers(h, label, errors, "previousCount currentCount previousTop5 currentTop5 sampleHours", integer=True)
    _numbers(h, label, errors, "previousMedianSP currentMedianSP previousMedianOR currentMedianOR", 1)
    _numbers(h, label, errors, "prev7Avg prev3Avg")
    for prefix in ("previous", "current"):
        count, top, n = h.get(prefix + "Count"), h.get(prefix + "Top5"), h.get("sampleHours")
        if model.number(count) and model.number(n) and count > n:
            errors.append(f"{label}.{prefix}Count: Cannot exceed sampleHours.")
        if model.number(top) and model.number(count) and top > count:
            errors.append(f"{label}.{prefix}Top5: Cannot exceed {prefix}Count.")


def _summaries(raw, prepared, path, errors, warnings):
    for field in ("rank3d", "rank7d", "org3d", "org7d", "ad3d", "ad7d"):
        old = raw.get(field)
        if old is None:
            continue
        is_rank = field.startswith("rank")
        if (not isinstance(old, list) or len(old) not in ((2,) if is_rank else (2, 3))
                or any(x is not None and not model.number(x) for x in old)
                or any(x is not None and x < int(is_rank) for x in old[:2])):
            errors.append(f"{path}.{field}: Invalid summary array.")
            continue
        values = prepared[field]
        if old[:2] != values[:2]:
            warnings.append(f"{path}.{field}: Recalculated from complete calendar periods, incomplete periods are null.")
        elif len(old) == 3 and old[2] != values[2] and not (old[0] == 0 and old[2] == 999):
            warnings.append(f"{path}.{field}: Corrected percentage change from period totals.")


def _product(p, raw, ds, path, errors, warnings, generated, as_of, cutoff):
    for key in ("brand", "actionReason", "counterEvidence"):
        if not _text(p.get(key)):
            errors.append(f"{path}.{key}: Required.")
    for key in ("image", "link"):
        if p.get(key) is not None and not isinstance(p.get(key), str):
            errors.append(f"{path}.{key}: Expected a string or null.")
    if p.get("link") and isinstance(p["link"], str):
        target = re.search(r"/(?:dp|gp/product|gp/aw/d)/([A-Za-z0-9]{10})(?:[/?#]|$)", p["link"])
        if target and target[1].upper() != p.get("asin"):
            errors.append(f"{path}.link: Product URL does not match this ASIN.")
    action = p.get("actionCode")
    if not _text(action) or action not in VALID_ACTIONS:
        errors.append(f"{path}.actionCode: Expected one of {sorted(VALID_ACTIONS)}.")
    elif p.get("actionLabel") != model.ACTIONS[action]:
        errors.append(f"{path}.actionLabel: Conflicts with actionCode.")
    anchor = bool(ds.get("anchorAsin") and ds["anchorAsin"] == p.get("asin"))
    if p.get("isAnchor") is not anchor or (action == "anchor") != anchor:
        errors.append(f"{path}: anchorAsin, isAnchor and actionCode must agree.")
    bullets = p.get("actionBullets")
    if not isinstance(bullets, list) or not bullets or not all(_text(item) for item in bullets):
        errors.append(f"{path}.actionBullets: Expected one or more non-empty recommendations.")
    if isinstance(bullets, list) and any(isinstance(t, str) and
            (not re.sub(r"^\s*\d+(?:\.(?!\d)|[、)）])\s*", "", t).strip() or "\n" in t.strip()) for t in bullets):
        errors.append(f"{path}.actionBullets: Give each recommendation its own non-empty item.")
    if not isinstance(p["painPoints"], list) or not all(_text(item) for item in p["painPoints"]):
        errors.append(f"{path}.painPoints: Expected a list of non-empty strings.")
    if p.get("conditionalPrice") is not None and not any(_text(p.get(k)) for k in
            ("promotionCondition", "dealNote", "promoNote", "couponNote")):
        errors.append(f"{path}.conditionalPrice: Specify the terms of this discount.")
    if p.get("liveCheckedAt") is not None:
        stamp = _time(p["liveCheckedAt"], path + ".liveCheckedAt", errors, generated, as_of)
        if stamp and generated and as_of not in (stamp.date(), stamp.astimezone(generated.tzinfo).date()):
            errors.append(f"{path}.liveCheckedAt: Must be on asOfDate.")
    for key in ("reviewCheckedAt", "otherOfferCheckedAt"):
        if p.get(key) is not None:
            _time(p[key], path + "." + key, errors, generated, as_of)
    _observations(p, path, errors, "buyboxNow")
    if p.get("effectivePrice") is None and p.get("buyboxNow") is None:
        explained = any(_text(p.get(k)) for k in ("priceSummary", "availabilityNote", "otherOfferNote"))
        if p.get("hasBuyBox") is True or not explained:
            errors.append(f"{path}: Missing effectivePrice / buyboxNow. Explain unavailable prices in priceSummary and keep unknown status null.")
        elif p.get("hasBuyBox") is None:
            warnings.append(f"{path}: No confirmed purchase status or price. Exclude from price comparisons.")
    if p.get("hasBuyBox") is False and p.get("highPrice") is None:
        warnings.append(f"{path}: High price prompt not confirmed. No high-price cause will be shown.")
    if p.get("hasBuyBox") is False and not p.get("hourlyBuyBox"):
        warnings.append(f"{path}: Missing hourlyBuyBox history for a lost Buy Box.")
    _daily(p, path, errors, generated, as_of, cutoff)
    _hourly(p, path, errors, generated, as_of)
    _summaries(raw, p, path, errors, warnings)


def validated_snapshot(data):
    """Return (prepared, errors, warnings). Only use prepared when errors is empty."""
    errors, warnings = [], []
    _scan(data, "$", errors)
    if isinstance(data,dict) and 'study' in data:
        errors.append('study 由程序根据实际结果计算，不能填写。')
    if not isinstance(data, dict):
        return data, errors + ["Top level must be an object."], warnings
    try:
        prepared = model.prepare_snapshot(data)
    except ValueError as exc:
        return data, errors + [str(exc)], warnings
    except OverflowError:
        return data, errors + ["Date or numeric value is outside the supported range."], warnings
    generated = _time(data.get("generatedAt"), "generatedAt", errors, None)
    ids = set()
    observations = set()
    raw_datasets = model.objects(data.get("datasets"))
    for i, ds in enumerate(_list(prepared, "datasets", "$", errors, True)):
        path = f"datasets[{i}]"
        key = ds.get("id")
        if not _text(key) or key in ids:
            errors.append(f"{path}.id: Missing or duplicate dataset ID.")
        else:
            ids.add(key)
        for field in ("name", "marketplace", "currency"):
            if not _text(ds.get(field)):
                errors.append(f"{path}.{field}: Required.")
        as_of = _date(ds.get("asOfDate"), path + ".asOfDate", errors)
        if generated and as_of and as_of > generated.date():
            errors.append(f"{path}.asOfDate: Cannot be after generatedAt.")
        products = _list(ds, "products", path, errors, True)
        raw_products = model.objects(raw_datasets[i].get("products"))
        cutoff = _sources(ds, products, path, errors, as_of, generated)
        seen = set()
        for j, product in enumerate(products):
            label = f"{path}.products[{j}]"
            asin = product.get("asin")
            if not _text(asin) or not ASIN.fullmatch(asin):
                errors.append(f"{label}.asin: Expected 10 alphanumeric characters.")
            elif asin in seen:
                errors.append(f"{label}.asin: Duplicate ASIN {asin}.")
            else:
                seen.add(asin)
                label += f"({asin})"
                observation = (as_of, str(ds["marketplace"]).strip().upper(), asin)
                if observation in observations:
                    errors.append(f"{label}: Duplicate ASIN across datasets for the same marketplace and asOfDate.")
                observations.add(observation)
            _product(product, raw_products[j], ds, label, errors, warnings, generated, as_of, cutoff)
            if not errors:
                validate_forecasts(ds, product, label, generated, errors)
                try:
                    operations.validate(ds,product)
                    if product.get('operations') and ds.get('reviewMode','live')!='blind' and generated.date()!=as_of:
                        raise ValueError('仅能在实际做出判断的当天保存，不能倒签。')
                except (ValueError,TypeError,KeyError) as exc:
                    errors.append(f'{label}: {exc}')
        anchor = ds.get("anchorAsin")
        if not anchor:
            warnings.append(f"{path}: No anchorAsin set (可补充本品 ASIN 开启对比).")
        elif not _text(anchor) or anchor not in seen:
            errors.append(f"{path}.anchorAsin: Expected an ASIN from this dataset.")
    return prepared, errors, warnings


def validate(data):
    """Backward-compatible public API."""
    return validated_snapshot(data)[1:]


def main():
    ap = argparse.ArgumentParser(description="Validate competitor workbench snapshot.json")
    ap.add_argument("--input", required=True, help="Path to snapshot.json")
    ap.add_argument("--pics-dir", help="Also verify the four-format local/embedded product images")
    ap.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    args = ap.parse_args()
    try:
        prepared, errors, warnings = validated_snapshot(model.load_json(args.input))
        if not errors:
            base = Path(args.input).parent
            pics = Path(args.pics_dir) if args.pics_dir else base / 'pics'
            declared = any(p.get("image") for ds in prepared["datasets"] for p in ds["products"])
            if args.pics_dir or pics.is_dir() or declared:
                resolve_images(prepared, pics, base)
            else:
                warnings.append("No images supplied. Use --pics-dir to verify all ASIN images before writing history.")
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        errors, warnings = [str(exc)], []
    for w in warnings:
        print(f"[WARN]  {w}")
    for e in errors:
        print(f"[ERROR] {e}")
    if errors or (args.strict and warnings):
        print(f"Validation FAILED: {len(errors)} error(s), {len(warnings)} warning(s).")
        sys.exit(1)
    print(f"Validation PASSED: 0 errors, {len(warnings)} warning(s).")


if __name__ == "__main__":
    main()
