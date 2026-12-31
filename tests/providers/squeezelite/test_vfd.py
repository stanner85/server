"""Menu controls on players with a graphic VFD."""

from unittest.mock import AsyncMock, MagicMock

from aioslimproto.models import ButtonCode, RemoteCode, VisualisationType

from music_assistant.providers.squeezelite.vfd import VFDMenu


async def test_now_playing_shows_stopped_queue_and_plays_selected_index() -> None:
    """Use the same current-row request and playlist index commands as the Radio."""
    client = MagicMock(powered=True, menu_active=True, player_id="boom", current_media=None)
    client.show_menu = AsyncMock()
    browse = AsyncMock(
        side_effect=[
            {"item_loop": [{"id": "appletNowPlaying", "text": "Now Playing", "node": "home"}]},
            {
                "mode": "stop",
                "playlist_tracks": 2,
                "playlist_cur_index": 1,
                "offset": 1,
                "item_loop": [
                    {
                        "track": "Artist - Second",
                        "artist": "Artist",
                        "params": {"playlist_index": 1},
                    },
                    {"text": "Clear queue"},
                ],
            },
            {
                "mode": "stop",
                "playlist_tracks": 2,
                "playlist_cur_index": 1,
                "offset": 0,
                "item_loop": [{"text": "First", "params": {"playlist_index": 0}}],
            },
            {},
        ]
    )
    menu = VFDMenu(client, browse)
    for key in (ButtonCode.BACK, ButtonCode.OK):
        await menu.handle({"type": "butn", "button": key})
    client.show_menu.assert_awaited_with("Stopped (2 of 2)", "Second")
    status = browse.await_args_list[1].args[0]
    assert (status.command, status.args, status.kwargs) == ("status", ["-", 1], {"menu": "menu"})
    await menu.handle({"type": "butn", "button": ButtonCode.KNOB_RIGHT})
    client.show_menu.assert_awaited_with("Queue (1 of 2)", "First")
    await menu.handle({"type": "butn", "button": ButtonCode.OK})
    jump = browse.await_args_list[-1].args[0]
    assert (jump.command, jump.args) == ("playlist", ["index", 0])


async def test_empty_queue_is_explicit() -> None:
    """An empty queue leaves a useful screen instead of falling through to the clock."""
    client = MagicMock(powered=True, menu_active=False, current_media=None)
    client.show_menu = AsyncMock()
    menu = VFDMenu(client, AsyncMock(return_value={"playlist_tracks": 0}))
    await menu.handle({"type": "ir", "code": RemoteCode.NOW_PLAYING})
    client.show_menu.assert_awaited_once_with("Now Playing", "Queue empty")


async def test_boom_wheel_and_library_order() -> None:
    """The Boom sends individual button ticks, and one push opens exactly one level."""
    client = MagicMock(powered=True, menu_active=True, player_id="boom", current_media=None)
    client.show_menu = AsyncMock()
    browse = AsyncMock(
        return_value={
            "item_loop": [
                {"node": "home", "text": "Now Playing", "weight": 1},
                {"node": "home", "text": "My Music", "id": "myMusic", "isANode": 1, "weight": 11},
                {"node": "myMusic", "text": "Artists", "weight": 45},
                {"node": "myMusic", "text": "Albums", "weight": 50},
                {"node": "myMusic", "text": "Favorites", "weight": 40},
            ]
        }
    )
    menu = VFDMenu(client, browse)
    await menu.handle({"type": "butn", "button": 0x2000D})
    await menu.handle({"type": "butn", "button": 0x1005B})
    client.show_menu.assert_awaited_with("Squeezebox (2 of 2)", "My Music")
    assert not await menu.handle({"type": "butn", "button": 0x1000E})
    await menu.handle({"type": "butn", "button": 0x2000E})
    client.show_menu.assert_awaited_with("My Music (1 of 3)", "Artists")
    await menu.handle({"type": "butn", "button": 0x1005B})
    client.show_menu.assert_awaited_with("My Music (2 of 3)", "Albums")
    await menu.handle({"type": "butn", "button": 0x1005A})
    client.show_menu.assert_awaited_with("My Music (1 of 3)", "Artists")
    await menu.handle({"type": "butn", "button": 0x2000D})
    client.show_menu.assert_awaited_with("Squeezebox (2 of 2)", "My Music")
    browse.assert_awaited_once()


async def test_vfd_browse_and_play() -> None:
    """Resolve the action shared by the track list with the selected row's parameters."""
    client = MagicMock(powered=True, menu_active=True, player_id="boom", current_media=None)
    client.show_menu = AsyncMock()
    browse = AsyncMock(
        side_effect=[
            {
                "item_loop": [
                    {
                        "text": "Tracks",
                        "node": "home",
                        "actions": {
                            "go": {"cmd": ["browselibrary", "items"], "params": {"mode": "tracks"}}
                        },
                    }
                ]
            },
            {
                "base": {
                    "actions": {
                        "play": {
                            "cmd": ["playlistcontrol"],
                            "itemsParams": "commonParams",
                            "params": {"cmd": "load"},
                        }
                    }
                },
                "item_loop": [
                    {"text": "First", "commonParams": {"track_id": 1}},
                    {"text": "東京\n서울", "commonParams": {"track_id": 2}},
                ],
            },
            {},
        ]
    )
    menu = VFDMenu(client, browse)
    await menu.handle({"type": "ir", "code": RemoteCode.LEFT})
    await menu.handle({"type": "butn", "button": ButtonCode.OK})
    await menu.handle({"type": "knob", "position": 1})
    client.show_menu.assert_awaited_with("Tracks (2 of 2)", "東京")
    await menu.handle({"type": "ir", "code": RemoteCode.PLAY})
    assert browse.await_args is not None
    command = browse.await_args.args[0]
    assert command.player_id == "boom"
    assert command.command == "playlistcontrol"
    assert command.kwargs == {"cmd": "load", "track_id": 2}
    client.show_menu.assert_awaited_with()


async def test_vfd_details_and_timeout() -> None:
    """Right shows the artist first; Play after timeout cannot activate a stale selection."""
    client = MagicMock(powered=True, menu_active=False)
    client.show_menu = AsyncMock()
    client.current_media.metadata = {"artist": "서울", "title": "東京"}
    client.current_media.mime_type = "audio/flac"
    browse = AsyncMock()
    menu = VFDMenu(client, browse)
    await menu.handle({"type": "ir", "code": RemoteCode.RIGHT})
    client.show_menu.assert_awaited_with("Artist (1 of 4)", "서울")
    client.menu_active = True
    await menu.handle({"type": "cli", "key": "arrow_down"})
    client.show_menu.assert_awaited_with("Title (2 of 4)", "東京")
    client.menu_active = False
    assert not await menu.handle({"type": "butn", "button": ButtonCode.PLAY})
    browse.assert_not_awaited()


async def test_select_visual_with_remote() -> None:
    """Select a native meter from the track details using only arrow keys."""
    client = MagicMock(powered=True, menu_active=True)
    client.current_media.metadata = {"artist": "서울"}
    client.current_media.mime_type = "audio/flac"
    client.display_control.visualisation_type = VisualisationType.NONE
    client.show_menu = AsyncMock()
    client.configure_display = AsyncMock()
    menu = VFDMenu(client, AsyncMock())
    for key in (
        RemoteCode.RIGHT,
        RemoteCode.UP,
        RemoteCode.RIGHT,
        RemoteCode.DOWN,
        RemoteCode.RIGHT,
    ):
        await menu.handle({"type": "ir", "code": key})
    client.configure_display.assert_awaited_once_with(
        visualisation=VisualisationType.VU_METER_DIGITAL
    )
    client.show_menu.assert_awaited_with()


async def test_the_wheel_of_a_boom_changes_its_tone() -> None:
    """Audio Settings follows the library rows; turning right raises a value, as does up."""
    client = MagicMock(powered=True, menu_active=True, player_id="boom", current_media=None)
    client.show_menu = AsyncMock()
    values = {"bass": 0, "treble": 0, "stereo_xl": 0}

    async def adjust(key: str, step: int) -> int:
        values[key] += step
        return values[key]

    browse = AsyncMock(return_value={"item_loop": [{"node": "home", "text": "Now Playing"}]})
    menu = VFDMenu(client, browse, adjust)

    async def press(*buttons: ButtonCode) -> None:
        for button in buttons:
            await menu.handle({"type": "butn", "button": button})

    await press(ButtonCode.BACK, ButtonCode.KNOB_RIGHT)
    client.show_menu.assert_awaited_with("Squeezebox (2 of 2)", "Audio Settings")
    await press(ButtonCode.OK)
    client.show_menu.assert_awaited_with("Audio Settings (1 of 3)", "Bass")
    await press(ButtonCode.OK)
    client.show_menu.assert_awaited_with("Bass (-23 to +23)", "+0")
    await press(ButtonCode.KNOB_RIGHT, ButtonCode.KNOB_RIGHT)
    client.show_menu.assert_awaited_with("Bass (-23 to +23)", "+2")
    await press(ButtonCode.KNOB_LEFT, ButtonCode.DOWN, ButtonCode.DOWN)
    client.show_menu.assert_awaited_with("Bass (-23 to +23)", "-1")
    await press(ButtonCode.UP, ButtonCode.OK, ButtonCode.KNOB_LEFT)
    client.show_menu.assert_awaited_with("Audio Settings (3 of 3)", "StereoXL")
    await press(ButtonCode.OK, ButtonCode.KNOB_RIGHT)
    client.show_menu.assert_awaited_with("StereoXL", "Low")
    assert values == {"bass": 0, "treble": 0, "stereo_xl": 1}
    await press(ButtonCode.BACK, ButtonCode.BACK)
    client.show_menu.assert_awaited_with("Squeezebox (2 of 2)", "Audio Settings")
