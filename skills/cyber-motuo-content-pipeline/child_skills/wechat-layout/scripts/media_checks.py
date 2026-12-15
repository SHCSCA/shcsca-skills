"""Checks for actual local cover and motion files in 2.4.0, and 3.0, shared by render and audit."""
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse

from format_rules import VERSION
CURRENT = ("2.4.0", VERSION)
ROLE_TIERS = {"lead": "deep_feature", "support_1": "quick_take", "support_2": "quick_take"}


def text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_contract(article, manifest):
    errors = []
    for key in ("article_id", "issue_id", "batch_role", "author", "title", "summary"):
        if not text(article.get(key)):
            errors.append(f"Current format requires {key}.")
    role = article.get("batch_role")
    if not text(role) or role not in ROLE_TIERS or ROLE_TIERS[role] != article.get("article_tier"):
        errors.append("batch_role must be lead/deep_feature or support_1 or support_2/quick_take.")
    if manifest is None:
        return errors
    for key in ("article_id", "issue_id", "batch_role"):
        if article.get(key) != manifest.get(key):
            errors.append(f"Manifest {key} does not match.")
    if manifest.get("article_title") != article.get("title"):
        errors.append("Manifest article_title does not match.")
    assets = manifest.get("assets", [])
    covers = [a for a in assets if a.get("kind") == "cover"]
    if len(covers) != 1:
        errors.append("Use exactly one cover entry for both local cover files.")
    elif (not all(text(covers[0].get(k)) for k in ("file", "square_file"))
          or covers[0]["file"] == covers[0]["square_file"]
          or covers[0].get("embed_in_body") is not False):
        errors.append("Use separate file and square_file on the cover with embed_in_body=false.")
    for asset in assets:
        name = asset.get("asset_id", "?")
        if asset.get("is_placeholder") is not False:
            errors.append(f"{name}: replace the placeholder and set is_placeholder=false.")
        if asset.get("kind") != "cover" and asset.get("embed_in_body") is not False:
            for field in ("alt", "story_beat", "evidence_role"):
                if not text(asset.get(field)):
                    errors.append(f"{name}: missing {field}.")
        if asset.get("url"):
            address = urlparse(asset["url"])
            if address.scheme not in ("http", "https") or not address.hostname:
                errors.append(f"{name}: expected a hosted asset URL.")
    return errors


def cover_verified(cover):
    result = cover.get("preview_result")
    return isinstance(result, dict) and all(
        result.get(k) is True for k in ("wide_mobile_verified", "square_mobile_verified")
    )


def inspect_files(manifest, root):
    """Check dimensions from file bytes. MIME extensions alone do not prove motion."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return ["Install Pillow to verify article covers and animated GIFs."]
    root = Path(root).resolve()
    errors, gifs, urls = [], set(), set()
    for asset in manifest.get("assets", []):
        kind = asset.get("kind")
        if kind != "cover" and (kind != "gif" or asset.get("embed_in_body") is False):
            continue
        for key in (("file", "square_file") if kind == "cover" else ("file",)):
            label = f"{asset.get('asset_id', '?')}.{key}"
            try:
                value = asset.get(key)
                if not text(value) or urlparse(value).scheme or Path(value).is_absolute():
                    raise ValueError("a relative local file is required")
                path = (root / value).resolve()
                if root not in path.parents or not path.is_file():
                    raise ValueError("missing file or path outside manifest directory")
                with Image.open(path) as im:
                    if kind == "cover":
                        if im.format not in {"JPEG", "PNG", "WEBP"} or getattr(im, "is_animated", False):
                            raise ValueError("expected a static PNG, JPEG or WebP cover")
                        w, h = ImageOps.exif_transpose(im).size
                        if key == "square_file" and w != h:
                            raise ValueError("expected a 1:1 square cover")
                        if key == "file" and abs(w/h - 2.35) > 0.035:
                            raise ValueError("expected a 2.35:1 wide cover")
                    else:
                        if im.format != "GIF" or not im.is_animated:
                            raise ValueError("GIF must contain actual motion")
                        first = im.convert("RGBA").tobytes()
                        changed = False
                        for frame in range(1, im.n_frames):
                            im.seek(frame)
                            if im.convert("RGBA").tobytes() != first:
                                changed = True
                        if not changed:
                            raise ValueError("GIF frames do not change")
                        digest = sha256(path.read_bytes()).digest()
                        url = asset.get("url")
                        if digest in gifs or (url and url in urls):
                            raise ValueError("duplicate GIF cannot count as another demonstration")
                        gifs.add(digest)
                        if url:
                            urls.add(url)
            except (OSError, ValueError, EOFError, SyntaxError, Image.DecompressionBombError) as exc:
                errors.append(f"{label}: {exc}.")
    return errors
