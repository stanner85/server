"""Cache first-party LMS and Noto assets for a local VFD installation."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import aiohttp

from .sounds import read_limited

if TYPE_CHECKING:
    from aioslimproto.client import SlimClient

    from music_assistant.mass import MusicAssistant

LOGGER = logging.getLogger(__name__)
LMS = (
    "https://raw.githubusercontent.com/LMS-Community/slimserver/"
    "5f239104a929e2f0d79482247b92f339e7c962f2/Graphics"
)
NOTO = (
    "https://raw.githubusercontent.com/notofonts/noto-cjk/"
    "f8d157532fbfaeda587e826d4cd5b21a49186f7c/Sans/OTF/Japanese"
)
CJK = "NotoSansCJKjp-Regular.otf"
DIGESTS = {
    "standard.1.font.bmp": "3ff6ab7c582f8cbf285892951d42357acc955b664b1c4cd46f84a31710121def",
    "standard.2.font.bmp": "936bbc97bc0240f428b1e386aa96d732f460021d55b35146b30e39a2751c7b73",
    "full.2.font.bmp": "d3772456a37855d42352007e60182c98946dd89ac027a401bbde4f198aa375a5",
    "standard_n.1.font.bmp": "e3f701970369e7bc6ffb83e8c8583ef1afa73fd4820f51c88faeb0cb5cef4fd0",
    "standard_n.2.font.bmp": "ff8cd54d282d0c5d8bc2de63bfcd87f2c5d7719cd0da3e8d649ef6a49aba5f8c",
    "full_n.2.font.bmp": "81f26c25ee34e56dd1a82027dfa0aa53eee6bec0a3cd6a47dbcc3b987163a14c",
    CJK: "68a3fc98800b2a27b371f2fb79991daf3633bd89309d4ffaa6946fd587f375b5",
}
_locks: dict[Path, asyncio.Lock] = {}


async def prepare(mass: MusicAssistant, client: SlimClient) -> None:
    """Activate cached fonts after the player connects, independently of audio setup."""
    root = Path(mass.cache_path) / "squeezelite-vfd"
    suffix = "_n" if client.device_type == "boom" else ""
    names = (
        f"full{suffix}.2.font.bmp",
        f"standard{suffix}.1.font.bmp",
        f"standard{suffix}.2.font.bmp",
        CJK,
    )
    for name in names:
        try:
            await _ensure(mass.http_session, root / name)
        except (OSError, aiohttp.ClientError) as err:
            LOGGER.warning("VFD font %s unavailable; using fallback where needed: %s", name, err)
    if client.connected and not mass.closing:
        await client.configure_display(font_dir=str(root))


async def _ensure(session: aiohttp.ClientSession, path: Path) -> None:
    async with _locks.setdefault(path, asyncio.Lock()):
        if await asyncio.to_thread(_verified, path):
            return
        cjk = path.name == CJK
        url = f"{NOTO if cjk else LMS}/{path.name}"
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
            response.raise_for_status()
            data = await read_limited(response, 20 * 1024 * 1024 if cjk else 64 * 1024)
        await asyncio.to_thread(_store, path, data)


def _verified(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() == DIGESTS[path.name]:
            return True
    path.unlink()
    return False


def _store(path: Path, data: bytes) -> None:
    if hashlib.sha256(data).hexdigest() != DIGESTS[path.name]:
        msg = f"Unexpected digest for {path.name}"
        raise OSError(msg)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_bytes(data)
    partial.replace(path)
