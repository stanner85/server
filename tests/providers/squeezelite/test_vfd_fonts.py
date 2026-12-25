"""VFD asset cache tests without external network requests."""

import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from music_assistant.providers.squeezelite import vfd_fonts


async def test_cache_rejects_changed_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed download must not leave a bad font for the renderer."""
    path = tmp_path / "full_n.2.font.bmp"
    path.write_bytes(b"corrupt")
    monkeypatch.setitem(vfd_fonts.DIGESTS, path.name, hashlib.sha256(b"verified").hexdigest())
    monkeypatch.setattr(vfd_fonts, "read_limited", AsyncMock(side_effect=[b"invalid", b"verified"]))
    session = MagicMock()
    session.get.return_value.__aenter__.return_value = MagicMock()
    with pytest.raises(OSError, match="Unexpected digest"):
        await vfd_fonts._ensure(session, path)
    assert not path.exists()
    await vfd_fonts._ensure(session, path)
    await vfd_fonts._ensure(session, path)
    assert path.read_bytes() == b"verified"
    assert session.get.call_count == 2


@pytest.mark.parametrize("model", ["boom", "squeezebox2"])
async def test_activate_font_directory(
    model: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Share the CJK fallback and fetch only the bitmap sizes used by this player."""
    mass = MagicMock(cache_path=tmp_path, closing=False)
    client = MagicMock(device_type=model, connected=True, configure_display=AsyncMock())
    ensure = AsyncMock()
    monkeypatch.setattr(vfd_fonts, "_ensure", ensure)
    await vfd_fonts.prepare(mass, client)
    suffix = "_n" if model == "boom" else ""
    assert {call.args[1].name for call in ensure.await_args_list} == {
        f"full{suffix}.2.font.bmp",
        f"standard{suffix}.1.font.bmp",
        f"standard{suffix}.2.font.bmp",
        vfd_fonts.CJK,
    }
    client.configure_display.assert_awaited_once_with(font_dir=str(tmp_path / "squeezelite-vfd"))
    client.connected = False
    await vfd_fonts.prepare(mass, client)
    assert client.configure_display.await_count == 1
