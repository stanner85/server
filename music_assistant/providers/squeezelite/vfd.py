"""Two-line navigation for the graphic Squeezebox players."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from aioslimproto.cli import SlimCLICommand
from aioslimproto.models import ButtonCode, PlayerState, RemoteCode, VisualisationType
from music_assistant_models.errors import MusicAssistantError

from .constants import CONF_BASS, CONF_STEREO_XL, CONF_TREBLE

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioslimproto.client import SlimClient

    from .browselibrary import BrowseLibraryHandler

PAGE_SIZE = 50
TONE_CONTROLS = {CONF_BASS: "Bass", CONF_TREBLE: "Treble", CONF_STEREO_XL: "StereoXL"}
STEREO_XL_LEVELS = ("Off", "Low", "Medium", "High")
VISUALS = {
    VisualisationType.NONE: "Text only",
    VisualisationType.VU_METER_DIGITAL: "VU meter",
    VisualisationType.SPECTRUM_SMALL: "Small spectrum",
    VisualisationType.SPECTRUM_ANALYZER: "Spectrum",
}
REMOTE: dict[int, str] = {
    RemoteCode.UP: "up",
    RemoteCode.DOWN: "down",
    RemoteCode.LEFT: "left",
    RemoteCode.RIGHT: "right",
    RemoteCode.PLAY: "play",
    RemoteCode.ADD: "add",
    RemoteCode.NOW_PLAYING: "now_playing",
    RemoteCode.BROWSE: "home",
}
BUTTONS: dict[int, str] = {
    ButtonCode.KNOB_LEFT: "up",
    ButtonCode.KNOB_RIGHT: "down",
    ButtonCode.UP: "up",
    ButtonCode.DOWN: "down",
    ButtonCode.BACK: "left",
    ButtonCode.OK: "right",
    ButtonCode.PLAY: "play",
    ButtonCode.ADD: "add",
}


@dataclass
class Page:
    """A menu level with its own selection and shared row actions."""

    title: str
    rows: list[dict[str, Any]]
    actions: dict[str, Any] = field(default_factory=dict)
    index: int = 0
    queue_index: int | None = None
    queue_size: int = 0
    current: bool = False
    # the setting this page changes, instead of listing rows
    tone: str | None = None


class VFDMenu:
    """Drive the existing browse handler with physical and remote navigation keys."""

    def __init__(
        self,
        client: SlimClient,
        browse: BrowseLibraryHandler,
        adjust_tone: Callable[[str, int], Awaitable[int]] | None = None,
    ) -> None:
        """
        Bind navigation to a single player connection.

        :param adjust_tone: Adds a step to a tone setting and returns its value, for a
            player that has tone controls.
        """
        self.client = client
        self._adjust_tone = adjust_tone
        self._browse = browse
        self._stack: list[Page] = []
        self._tree: list[dict[str, Any]] = []
        self._position = 0
        self._lock = asyncio.Lock()

    async def handle(self, data: dict[str, int | str]) -> bool:
        """Return whether this event was consumed as a menu action."""
        step = 1
        turned = False
        match data:
            case {"type": "ir", "code": int(code)}:
                key = REMOTE.get(code)
            case {"type": "butn", "button": int(button)}:
                key = BUTTONS.get(button)
                turned = button in (ButtonCode.KNOB_LEFT, ButtonCode.KNOB_RIGHT)
            case {"type": "knob", "position": position}:
                delta = (int(position) - self._position + 2**31) % 2**32 - 2**31
                self._position = int(position)
                if not delta:
                    return True
                step = abs(delta)
                turned = True
                key = "down" if delta > 0 else "up"
            case {"type": "cli", "key": name}:
                key = str(name).removeprefix("arrow_").removesuffix(".single")
            case _:
                return False
        if not key or (key not in REMOTE.values() and key != "visual") or not self.client.powered:
            return False
        async with self._lock:
            if not self.client.menu_active:
                self._stack.clear()
            if not self._stack and key in ("play", "add"):
                return False
            try:
                await self._navigate(key, step, turned)
            except MusicAssistantError, NotImplementedError:
                await self.client.show_menu("Music Assistant", "Unavailable")
        return True

    async def _navigate(self, key: str, step: int, turned: bool = False) -> None:
        if key == "visual" or (
            key == "now_playing"
            and not self._stack
            and self.client.current_media
            and self.client.state == PlayerState.PLAYING
        ):
            modes = list(VISUALS)
            current = self.client.display_control.visualisation_type
            index = modes.index(current) + 1 if current in modes else 0
            await self._set_visual(modes[index % len(modes)])
            return
        if key == "now_playing":
            self._stack.clear()
            await self._queue()
        elif key == "home" or not self._stack:
            self._stack.clear()
            if (
                key == "right"
                and self.client.current_media
                and self.client.state != PlayerState.STOPPED
            ):
                self._details()
            else:
                result = await self._browse(SlimCLICommand(self.client.player_id, "menu", [], {}))
                self._tree = result["item_loop"]
                self._node("home", "Squeezebox")
                if self._adjust_tone:
                    self._stack[-1].rows.append({"text": "Audio Settings", "tone_menu": True})
        elif key == "left":
            self._stack.pop()
        elif tone := self._stack[-1].tone:
            if key == "right":
                self._stack.pop()
            elif key in ("up", "down") and self._adjust_tone:
                # the wheel moves down a list when turned right, but turns a value up
                await self._adjust_tone(tone, step if (key == "up") != turned else -step)
        else:
            page = self._stack[-1]
            if page.queue_index is not None and page.queue_size:
                if key in ("up", "down"):
                    index = (
                        page.queue_index + (step if key == "down" else -step)
                    ) % page.queue_size
                    await self._queue(index)
                elif (
                    key == "right"
                    and page.current
                    and self.client.current_media
                    and self.client.state == PlayerState.PLAYING
                ):
                    self._details()
                elif key in ("right", "play"):
                    await self._browse(
                        SlimCLICommand(
                            self.client.player_id, "playlist", ["index", page.queue_index], {}
                        )
                    )
                    self._stack.clear()
            elif page.rows:
                if key in ("up", "down"):
                    page.index = (page.index + (step if key == "down" else -step)) % len(page.rows)
                else:
                    await self._select(page, key)
        await self._show_page()

    async def _show_page(self) -> None:
        """Draw the top page, or the normal display when no menu is open."""
        if not self._stack:
            await self.client.show_menu()
            return
        page = self._stack[-1]
        if page.tone and self._adjust_tone:
            value = await self._adjust_tone(page.tone, 0)
            if page.tone == CONF_STEREO_XL:
                await self.client.show_menu(page.title, STEREO_XL_LEVELS[value])
            else:
                await self.client.show_menu(f"{page.title} (-23 to +23)", f"{value:+d}")
            return
        if not page.rows:
            await self.client.show_menu(
                page.title, "Queue empty" if page.queue_index is not None else "Empty"
            )
            return
        label = page.rows[page.index].get("label", page.title)
        heading = f"{label} ({page.index + 1} of {len(page.rows)})"
        if page.queue_index is not None:
            heading = f"{page.title} ({page.queue_index + 1} of {page.queue_size})"
        await self.client.show_menu(heading, page.rows[page.index]["text"].split("\n")[0])

    async def _queue(self, index: int | None = None) -> None:
        """Read one active queue row using the Radio's Now Playing request."""
        status = await self._browse(
            SlimCLICommand(
                self.client.player_id,
                "status",
                ["-" if index is None else index, 1],
                {"menu": "menu"},
            )
        )
        size = int(status.get("playlist_tracks") or 0)
        offset = int(status.get("offset") or 0)
        if size and offset >= size and index != 0:
            await self._queue(0)
            return
        rows = [r for r in status.get("item_loop", []) if "playlist_index" in r.get("params", {})]
        if rows:
            row = rows[0]
            artist = row.get("artist") or ""
            title = row.get("track") or row["text"].split("\n")[0]
            rows = [{"text": title.removeprefix(f"{artist} - ") if artist else title}]
        current = offset == status.get("playlist_cur_index", 0)
        name = "Now Playing" if current else "Queue"
        if current and status.get("mode") in ("stop", "pause"):
            name = "Stopped" if status["mode"] == "stop" else "Paused"
        page = Page(
            name if rows else "Now Playing",
            rows,
            queue_index=offset,
            queue_size=size if rows else 0,
            current=current,
        )
        if self._stack and self._stack[-1].queue_index is not None:
            self._stack[-1] = page
        else:
            self._stack.append(page)

    def _node(self, node: str, title: str) -> None:
        rows = [row for row in self._tree if row.get("node") == node]
        # The Radio's weights promote Favorites above Artists. Preserve the
        # library's declared order on the two-line display instead.
        if node != "myMusic":
            rows.sort(key=lambda row: row.get("weight", 0))
        self._stack.append(Page(title, rows))

    def _details(self) -> None:
        media = self.client.current_media
        if not media:
            return
        rows = []
        for name, value in (
            ("Artist", media.metadata.get("artist")),
            ("Title", media.metadata.get("title")),
            ("Album", media.metadata.get("album")),
            ("Format", media.mime_type),
            ("Rate", media.metadata.get("samplerate")),
            ("Bits", media.metadata.get("samplesize")),
        ):
            if value:
                rows.append({"text": str(value), "label": name})
        current = self.client.display_control.visualisation_type
        rows.append({"label": "Visualizer", "text": VISUALS.get(current, "Select") + " >"})
        self._stack.append(Page("Now Playing", rows))

    async def _set_visual(self, mode: VisualisationType) -> None:
        self._stack.clear()
        await self.client.configure_display(visualisation=mode)
        await self.client.show_menu()

    async def _select(self, page: Page, key: str) -> None:
        row = page.rows[page.index]
        title = row["text"].split("\n")[0]
        if "visual" in row:
            await self._set_visual(row["visual"])
            return
        if "tone_menu" in row:
            rows = [{"text": text, "tone": name} for name, text in TONE_CONTROLS.items()]
            self._stack.append(Page(title, rows))
            return
        if "tone" in row:
            self._stack.append(Page(title, [], tone=row["tone"]))
            return
        if row.get("label") == "Visualizer":
            self._visual_menu()
            return
        if row.get("isANode"):
            self._node(row["id"], title)
            return
        if row.get("id") == "appletNowPlaying":
            await self._queue()
            return
        action_name = "go" if key == "right" else key
        action = row.get("actions", {}).get(action_name, page.actions.get(action_name))
        if not action or not action.get("cmd"):
            return
        command, *args = action["cmd"]
        params = {**action.get("params", {}), **row.get(action.get("itemsParams"), {})}
        start = row.get("offset", 0)
        if command != "playlistcontrol":
            args.extend([start, PAGE_SIZE])
        result = await self._browse(SlimCLICommand(self.client.player_id, command, args, params))
        if command == "playlistcontrol":
            if action.get("nextWindow") != "refresh":
                self._stack.clear()
            return
        if not isinstance(result, dict) or "item_loop" not in result:
            return
        rows = list(result["item_loop"])
        end = start + len(rows)
        if rows and end < result.get("count", 0):
            rows.append(
                {
                    "text": "More...",
                    "offset": end,
                    "actions": {"go": {"cmd": action["cmd"], "params": params}},
                }
            )
        self._stack.append(
            Page(page.title if start else title, rows, result.get("base", {}).get("actions", {}))
        )

    def _visual_menu(self) -> None:
        rows = [{"text": text, "visual": mode} for mode, text in VISUALS.items()]
        self._stack.append(Page("Visualizer", rows))
