"""Decode/re-encode avatars; uploaded names are never used as filesystem paths."""
import io
import os
import warnings
from pathlib import Path
from uuid import uuid4
from PIL import Image, UnidentifiedImageError


def avatar_root():
    return Path(os.getenv('AVATAR_DIR', str(Path(__file__).resolve().parents[1] / 'data/avatars'))).resolve()


def avatar_path(name):
    if not name or Path(name).name != name or not name.endswith('.png'):
        return None
    root = avatar_root()
    path = (root / name).resolve()
    return path if path.parent == root else None


def preview_avatar(content):
    if not content or len(content) > 2 * 1024 * 1024:
        raise ValueError('Ảnh phải có dung lượng tối đa 2 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as source:
                if source.format not in ('JPEG', 'PNG') or source.width * source.height > 16_000_000:
                    raise ValueError('Chỉ nhận JPEG/PNG tối đa 16 triệu điểm ảnh.')
                source.load()
                output = source.convert('RGB')
                output.thumbnail((512, 512))
                stream = io.BytesIO()
                output.save(stream, format='PNG')
                return stream.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise ValueError('Nội dung ảnh không hợp lệ.') from None


def save_avatar(content):
    safe = preview_avatar(content)
    root = avatar_root()
    root.mkdir(parents=True, exist_ok=True)
    name = uuid4().hex + '.png'
    with (root / name).open('xb') as handle:
        handle.write(safe)
    return name


def delete_avatar(name):
    path = avatar_path(name)
    if path:
        path.unlink(missing_ok=True)
