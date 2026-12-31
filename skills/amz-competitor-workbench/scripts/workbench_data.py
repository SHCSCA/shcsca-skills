"""Date-aware normalization shared by the workbench, its validator and history writer.

All calculations operate on a deep copy. Missing values stay missing. Validation
is a separate step, so conflicting inputs can be reported with their source paths.
"""
import json
import copy
import datetime as dt
import math
import re
from statistics import median
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ACTIONS = {
    "anchor": "本品锚点", "attack": "趁虚进攻", "watch": "重点盯防",
    "learn": "拆解借鉴", "internal": "同店防内耗", "hold": "暂不动",
}
_DATE = re.compile(r"(?:(\d{4})[-/])?(\d{1,2})[-/](\d{1,2})")
_CLOCK = re.compile(
    r"(?P<date>(?:\d{4}[-/])?\d{1,2}[-/]\d{1,2})[ T]+"
    r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2})(?::(?P<second>\d{2})(?:\.\d+)?)?|\s*时)"
    r"(?:\s*[–—~至]\s*(?P<end>\d{1,2}:\d{2}))?"
)
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def load_json(path):
    """All three commands reject duplicate fields and invalid JSON numbers."""
    def unique(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError(f"duplicate JSON field {name!r}")
            result[name] = value
        return result

    def reject(value):
        raise ValueError(f"invalid JSON number {value}")

    with open(path, encoding='utf-8-sig') as src:
        return json.load(src, object_pairs_hook=unique, parse_constant=reject)


def number(value):
    return (type(value) is int and value.bit_length() < 1024) or (type(value) is float and math.isfinite(value))


def objects(values):
    return [item for item in values if isinstance(item, dict)] if isinstance(values, list) else []


def parse_date(value, reference=None):
    """A short date refers to the closest calendar year, including across New Year."""
    match = _DATE.fullmatch(value.strip()) if isinstance(value, str) else None
    if not match:
        return None
    year, month, day = match.groups()
    if not year and not reference:
        return None
    years = [int(year)] if year else range(reference.year - 1, reference.year + 2)
    candidates = []
    for y in years:
        try:
            candidates.append(dt.date(y, int(month), int(day)))
        except ValueError:
            pass
    if not candidates or year:
        return candidates[0] if candidates else None
    return min(candidates, key=lambda date: abs(date - reference))


def _us_zone(local, pacific):
    """Prefer the system IANA database. Bare Windows Python lacks zone files."""
    name = "America/Los_Angeles" if pacific else "America/New_York"
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        # Post-2007 US rules. Older records need an explicit UTC offset.
        if local.year < 2007:
            return None
        march = dt.datetime(local.year, 3, 8, 2)
        nov = dt.datetime(local.year, 11, 1, 2)
        start = march + dt.timedelta(days=(6 - march.weekday()) % 7)
        end = nov + dt.timedelta(days=(6 - nov.weekday()) % 7)
        hours = (-8 if pacific else -5) + int(start <= local < end)
        return dt.timezone(dt.timedelta(hours=hours))


def parse_timestamp(value, reference=None, default_zone=None):
    """Return an aware datetime or None. Never inherit the computer's local zone."""
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if re.search(r"[+-]\d{2}:?[6-9]\d$", value):
        return None
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            return stamp
    except ValueError:
        pass
    text = value.split("·", 1)[0].strip()
    match = _CLOCK.search(text)
    if not match:
        return None
    date = parse_date(match["date"], reference)
    if not date:
        return None
    try:
        time = dt.time(int(match["hour"]), int(match["minute"] or 0), int(match["second"] or 0))
        if match["end"]:
            end_h, end_m = map(int, match["end"].split(":"))
            end = dt.time(end_h, end_m)
            if end < time:
                return None
            time = end
        local = dt.datetime.combine(date, time)
        zone = default_zone
        if "北京" in text or "Asia/Shanghai" in text:
            zone = dt.timezone(dt.timedelta(hours=8))
        elif "美西" in text or "America/Los_Angeles" in text or re.search(r"\bPT\b", text):
            zone = _us_zone(local, True)
        elif "美东" in text or "America/New_York" in text or re.search(r"\bET\b", text):
            zone = _us_zone(local, False)
        elif offset := re.search(r"(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d{2}))?$", text):
            h, m = int(offset[2]), int(offset[3] or 0)
            if m > 59:
                return None
            zone = dt.timezone(dt.timedelta(hours=h, minutes=m) * (-1 if offset[1] == "-" else 1))
        elif re.search(r"\b(?:UTC|GMT)\b", text) or text.endswith("Z"):
            zone = dt.timezone.utc
        return local.replace(tzinfo=zone) if zone else None
    except ValueError:
        return None


def daily_source_date(value, reference):
    match = _DATE.match(value.strip()) if isinstance(value, str) else None
    return parse_date(match[0], reference) if match else None


def _pacific_date(stamp):
    if stamp:
        # Use noon on the Pacific calendar day for the fallback's DST rule.
        local = stamp.astimezone(dt.timezone(dt.timedelta(hours=-8))).replace(tzinfo=None, hour=12)
        zone = _us_zone(local, True)
        if zone:
            return stamp.astimezone(zone).date()
    return None


def _aggregate(rows, field, end, width):
    if not end:
        return None
    values = [rows.get((end - dt.timedelta(days=i)).isoformat(), {}).get(field) for i in range(width)]
    if not all(number(n) for n in values):
        return None
    return median(values) if field == "rank" else round(sum(values), 8)


def growth(previous, current):
    if not number(previous) or not number(current):
        return None
    if not previous:
        return 0 if current == 0 else None
    return round((current - previous) * 100 / previous, 1)


def _windows(product, as_of, through):
    rows = {d["date"]: d for d in objects(product.get("daily")) if isinstance(d.get("date"), str)}
    # A missing final row may still have a separately observed live BSR.
    if as_of and number(product.get("latestRank")):
        key = as_of.isoformat()
        rows[key] = dict(rows.get(key, {}), rank=product["latestRank"])
    for field, end in (("rank", as_of), ("org", through), ("ad", through)):
        for width in (3, 7):
            name = f"{field}{width}d"
            old = product.get(name)
            if not product.get("daily") and isinstance(old, list) and len(old) >= 2:
                pair = old[:2]
            else:
                first_end = end - dt.timedelta(days=width) if end else None
                pair = [_aggregate(rows, field, first_end, width), _aggregate(rows, field, end, width)]
            product[name] = pair if field == "rank" else pair + [growth(*pair)]


def _hourly(product, as_of, hourly_time):
    """Read legacy date-suffixed measurements only on a corroborated sampling day."""
    sample = parse_timestamp(product.get("latestSpOrHourPT"), as_of) or hourly_time
    # Legacy American data used Pacific calendar labels. Current inputs specify the two dates.
    sample_day = _pacific_date(sample) if sample else None
    h = product.get("hourlyAdCompare")
    h = h if isinstance(h, dict) else {}
    current = parse_date(h.get("currentDate"), as_of) or sample_day
    previous = parse_date(h.get("previousDate"), as_of) or (current - dt.timedelta(days=1) if current else None)
    keywords = objects(product.get("keywords"))
    if h:
        # Legacy day-only labels are ambiguous without a keyword month/day reference.
        marker = _MONTHS[current.month - 1] + str(current.day) if current else ""
        confirmed = current and current == sample_day and any(
            marker + suffix in keyword for keyword in keywords for suffix in ("SpCount", "N", "HourCount")
        )
        for prefix, date in (("previous", previous), ("current", current)):
            h.setdefault(prefix + "Date", date.isoformat() if date else None)
            for suffix in ("", "Top5", "MedianSP", "MedianOR"):
                key = prefix + (suffix or "Count")
                old = f"day{date.day}{suffix}" if date else ""
                if confirmed and old in h:
                    h.setdefault(key, h[old])
            count = prefix + "Count"
            h.setdefault(count, None)
            if h.get("sampleHours") == 0 and h[count] == 0 and type(h[count]) is int:
                h[count] = None
        for key in list(h):
            if re.fullmatch(r"day\d{1,2}(?:Top5|MedianSP|MedianOR)?", key):
                del h[key]
    for keyword in keywords:
        for prefix in ("Or", "Sp"):
            field = prefix.lower() + "Updated"
            raw = keyword.get(prefix.lower() + "CapturedAt") or keyword.get(f"latest{prefix}TimePT")
            if raw and not keyword.get(field):
                keyword[field] = raw
        date = parse_date(keyword.get("hourlyDate"), as_of) or current
        if date and date == sample_day:
            prefix = _MONTHS[date.month - 1] + str(date.day)
            for field, suffixes in (
                ("hourlyOrMedian", ("OrMedian",)), ("hourlySpCount", ("SpCount",)),
                ("hourlySampleCount", ("N", "HourCount")), ("hourlySpMedian", ("SpMedian",)),
                ("hourlyOrCount", ("OrCount", "OrSamples")),
            ):
                for suffix in suffixes:
                    if prefix + suffix in keyword:
                        keyword.setdefault(field, keyword[prefix + suffix])
                        break
        for key in list(keyword):
            if re.fullmatch(r"(?:[a-z]{3})\d{1,2}(?:N|HourCount|SpCount|SpMedian|OrCount|OrMedian|OrSamples)", key):
                del keyword[key]
        fields = ("hourlyOrMedian", "hourlySpCount", "hourlySampleCount", "hourlySpMedian", "hourlyOrCount")
        for field in fields:
            keyword.setdefault(field, None)
        if keyword["hourlySampleCount"] == 0:
            for field in ("hourlyOrCount", "hourlySpCount"):
                if keyword[field] == 0 and type(keyword[field]) is int:
                    keyword[field] = None
        if date and any(keyword[field] is not None for field in fields):
            keyword.setdefault("hourlyDate", date.isoformat())


DAY_FIELDS = {"rank": "latestRank", "bsr": "latestBsr", "price": "effectivePrice",
              "buybox": "buyboxNow", "prime": "primeNow", "star": "star",
              "reviews": "reviews", "salesTier": "salesTier", "hasBuyBox": "hasBuyBox",
              "highPrice": "highPrice", "seller": "seller", "stockQty": "stockQty",
              "stockLimit": "stockLimit", "isLimitCapped": "isLimitCapped",
              "delivery": "delivery", "couponNow": "couponNow"}

# An optional separate observation makes precedence explicit when a historical
# price sheet and a later listing visit are combined. It cannot change identity.
LIVE_FIELDS = set(DAY_FIELDS.values()) | {
    "offerNow", "stockNote", "highPriceNote", "conditionalPrice", "brandPromotionPct",
    "couponNote", "promotionCondition", "dealNote", "otherOfferPrice", "otherOfferSeller",
    "otherOfferCheckedAt", "otherOfferSameSeller", "otherOfferFba", "otherOfferFulfilledBy",
    "variantCount", "fulfillment", "fbaFee", "promoNote", "availabilityNote", "otherPriceRecord",
}


def apply_live(p, as_of, generated):
    live = p.get("liveObservation")
    if live is None:
        return
    if not isinstance(live, dict) or not isinstance(live.get("source"), str) or not live["source"].strip():
        raise ValueError("liveObservation needs a source and capturedAt")
    if live.get("asin", p.get("asin")) != p.get("asin"):
        raise ValueError("liveObservation.asin must match the selected product")
    captured = parse_timestamp(live.get("capturedAt"), as_of)
    if not captured or not generated or as_of not in (captured.date(), captured.astimezone(generated.tzinfo).date()):
        raise ValueError("liveObservation.capturedAt must be on the business date with time zone")
    if captured > generated:
        raise ValueError("liveObservation.capturedAt is later than generatedAt")
    if not LIVE_FIELDS.intersection(live):
        raise ValueError("liveObservation needs fields such as latestRank or effectivePrice")
    for old_time in [p.get("liveCheckedAt")] + [
            d.get("time") for d in objects(p.get("daily")) if parse_date(d.get("date"), as_of) == as_of]:
        if old_time:
            previous = parse_timestamp(old_time, as_of)
            if previous is None or previous > captured:
                raise ValueError("liveObservation would replace a later or undated reading")
    for family in (("stockQty", "stockLimit", "isLimitCapped"),
                   ("hasBuyBox", "buyboxNow", "effectivePrice", "highPrice")):
        if set(family).intersection(live) and not set(family).issubset(live):
            raise ValueError("liveObservation must supply this group together: " + ", ".join(family))
    p["liveCheckedAt"] = live["capturedAt"]
    if "highPrice" in live:
        p["hasHighPrice"] = live["highPrice"]
        # Do not carry an obsolete promotion or previous seller's condition
        # from a price row into a new offer with different terms.
        for name in ("primeNow", "offerNow", "couponNow", "couponNote", "brandPromotionPct",
                     "conditionalPrice", "promotionCondition", "promoNote", "dealNote", "highPriceNote",
                     "otherOfferPrice", "otherOfferSeller", "otherOfferCheckedAt", "otherOfferSameSeller",
                     "otherOfferFba", "otherOfferFulfilledBy", "otherPriceRecord"):
            if name not in live:
                p.pop(name, None)
        p.setdefault("primeNow", None)
        p.setdefault("couponNow", None)
    for key in LIVE_FIELDS.intersection(live):
        p[key] = live[key]
    if isinstance(p.get("daily"), list) or p.get("daily") is None:
        if p.get("daily") is None:
            p["daily"] = []
        row = next((r for r in objects(p["daily"]) if parse_date(r.get("date"), as_of) == as_of), None)
        if row is None:
            row = {"date": as_of.isoformat()}
            p["daily"].append(row)
        row.update(time=live["capturedAt"], source=live["source"])
        if "hasBuyBox" in live:
            row.update(prime=p.get('primeNow'), couponNow=p.get('couponNow'), deal=None, dealInfo=p.get('dealNote'))
            row.pop('hasHighPrice', None)
            row.pop('offerNow', None)
        for day_key, product_key in DAY_FIELDS.items():
            if product_key in live:
                row[day_key] = live[product_key]


def prepare_snapshot(data):
    """Return a normalized deep copy. Call validated_snapshot before writing files."""
    result = copy.deepcopy(data)
    if not isinstance(result, dict):
        return result
    generated = parse_timestamp(result.get("generatedAt"))
    for ds in objects(result.get("datasets")):
        ds.setdefault("marketplace", "US")
        ds.setdefault("currency", "USD")
        if isinstance(ds.get("marketplace"), str):
            ds["marketplace"] = ds["marketplace"].strip().upper()
        if isinstance(ds.get("currency"), str):
            ds["currency"] = ds["currency"].strip().upper()
        ds.setdefault("asOfDate", generated.date().isoformat() if generated else None)
        if generated and not ds.get("displayTimeZone"):
            ds["displayTimeZone"] = generated.tzname() or generated.strftime("%z")
        as_of = parse_date(ds["asOfDate"])
        sources = {f["level"]: f.get("time") for f in objects(ds.get("freshness"))
                   if isinstance(f.get("level"), str)}
        daily_end = daily_source_date(sources.get("daily"), as_of)
        hourly_time = parse_timestamp(sources.get("hourly"), as_of)
        products = objects(ds.get("products"))
        for p in products:
            if isinstance(p.get("asin"), str):
                p["asin"] = p["asin"].strip().upper()
        if not ds.get("anchorAsin"):
            ds["anchorAsin"] = next((p.get("asin") for p in products if p.get("isAnchor") is True), None)
        if isinstance(ds.get("anchorAsin"), str):
            ds["anchorAsin"] = ds["anchorAsin"].strip().upper()
        for p in products:
            try:
                apply_live(p, as_of, generated)
            except ValueError as error:
                raise ValueError(f"{ds.get('id')}/{p.get('asin')}: {error}") from error
            p.setdefault("isAnchor", bool(ds["anchorAsin"] and p.get("asin") == ds["anchorAsin"]))
            if isinstance(p.get("actionCode"), str):
                p.setdefault("actionLabel", ACTIONS.get(p["actionCode"]))
            if p.get("highPrice") is None:
                p["highPrice"] = p.get("hasHighPrice")
            for field in ("keywords", "daily", "hourlyBuyBox", "painPoints"):
                if p.get(field) is None:
                    p[field] = []
            if p.get("effectivePrice") is None and number(p.get("buyboxNow")):
                p["effectivePrice"] = p["buyboxNow"]
            rows = objects(p["daily"])
            # A supplied live value fills only omissions. Never fix a conflicting number silently.
            if rows and as_of and len(rows) == len(p["daily"]):
                final = next((r for r in rows if parse_date(r.get("date"), as_of) == as_of), None)
                if final is None and p.get("liveCheckedAt"):
                    final = {"date": as_of.isoformat()}
                    rows.append(final)
                    p["daily"].append(final)
                if final is not None:
                    for day_key, live_key in DAY_FIELDS.items():
                        if live_key in p:
                            final.setdefault(day_key, p[live_key])
            score_days = []
            for row in rows:
                date = parse_date(row.get("date"), as_of)
                row.setdefault("org", None)
                row.setdefault("ad", None)
                if date:
                    row["date"] = date.isoformat()
                    if number(row["org"]) or number(row["ad"]):
                        score_days.append(date)
            if isinstance(p["daily"], list) and len(rows) == len(p["daily"]):
                p["daily"] = sorted(rows, key=lambda d: str(d.get("date")))
            through = parse_date(p.get("scoreThrough")) or daily_end or max(score_days, default=None)
            if p.get("scoreThrough") is None:
                p["scoreThrough"] = through.isoformat() if through else None
            _windows(p, as_of, through)
            _hourly(p, as_of, hourly_time)
            points = objects(p["hourlyBuyBox"])
            def point_time(point):
                if not point.get("label") and point.get("capturedAt"):
                    point["label"] = point["capturedAt"]
                return parse_timestamp(point.get("capturedAt") or point.get("label"), as_of,
                                       generated.tzinfo if generated else None)
            timed = [(point_time(point), point) for point in points]
            if (isinstance(p["hourlyBuyBox"], list) and len(points) == len(p["hourlyBuyBox"])
                    and all(t for t, _ in timed)):
                for stamp, point in timed:
                    point["sampleEpoch"] = int(stamp.timestamp() * 1000)
                p["hourlyBuyBox"] = sorted(points, key=lambda point: point["sampleEpoch"])
    return result
