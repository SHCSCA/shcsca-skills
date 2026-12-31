"""Offline ASIN photo resolution shared by preflight and rendering."""
import base64
import binascii
from pathlib import Path


IMAGE_SUFFIXES = ('.jpg', '.jpeg', '.png', '.webp', '.gif')


def image_url(blob):
    """Accept raster files only. Never fetch URLs or embed an arbitrary file."""
    if blob.startswith(b'\xff\xd8\xff') and b'\xff\xd9' in blob:
        mime = 'jpeg'
    elif blob.startswith(b'\x89PNG\r\n\x1a\n') and b'IHDR' in blob and b'IEND' in blob:
        mime = 'png'
    elif blob.startswith((b'GIF87a', b'GIF89a')):
        mime = 'gif'
    elif blob.startswith(b'RIFF') and blob[8:12] == b'WEBP':
        mime = 'webp'
    else:
        raise ValueError('图片不是完整的 JPG、PNG、WebP 或 GIF')
    return f'data:image/{mime};base64,' + base64.b64encode(blob).decode('ascii')


def resolve_images(data, pics_dir=None, base_dir=None):
    """Prefer the supplied ASIN file to an older embedded photo. Cache identical inputs."""
    folder = Path(pics_dir) if pics_dir else None
    base = Path(base_dir or '.')
    total = embedded = 0
    cache, errors = {}, []
    for ds in data['datasets']:
        for p in ds['products']:
            total += 1
            asin = p['asin']
            value = p.get('image') or ''
            try:
                img = None
                if folder:
                    img = next((folder / (asin + ext) for ext in IMAGE_SUFFIXES
                                if (folder / (asin + ext)).is_file()), None)
                if img is None and value.startswith('data:image/'):
                    key = value
                    if key not in cache:
                        header, _, payload = value.partition(',')
                        if not header.endswith(';base64') or not payload:
                            raise ValueError('请提供 base64 首图')
                        cache[key] = image_url(base64.b64decode(payload, validate=True))
                else:
                    if img is None:
                        if not value or '://' in value or value.startswith(('//', '\\\\')):
                            raise ValueError('请在 --pics-dir 提供同名首图或填入内嵌图片')
                        img = base / value
                        if img.suffix.lower() not in IMAGE_SUFFIXES:
                            raise ValueError('请提供本地商品首图')
                    key = img.resolve()
                    if key not in cache:
                        cache[key] = image_url(key.read_bytes())
                p['image'] = cache[key]
                embedded += 1
            except (ValueError, OSError, TypeError, binascii.Error) as exc:
                errors.append(f"{ds['id']}/{asin} 首图无法嵌入，{exc}")
    if errors:
        raise ValueError('\n'.join(errors))
    return embedded, total
