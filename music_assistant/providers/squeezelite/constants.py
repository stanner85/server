"""Constants for the Squeezelite player provider."""

from __future__ import annotations

from aioslimproto.models import PlayerState as SlimPlayerState
from aioslimproto.models import VisualisationType as SlimVisualisationType
from music_assistant_models.config_entries import ConfigEntry, ConfigValueOption
from music_assistant_models.enums import ConfigEntryType, PlaybackState, RepeatMode

CONF_CLI_TELNET_PORT = "cli_telnet_port"
CONF_CLI_JSON_PORT = "cli_json_port"
CONF_DISCOVERY = "discovery"
CONF_PORT = "port"
DEFAULT_SLIMPROTO_PORT = 3483
CONF_DISPLAY = "display"
CONF_CLOCK_12H = "clock_12h"
CONF_BRIGHTNESS_ON = "brightness_on"
CONF_BRIGHTNESS_OFF = "brightness_off"
BRIGHTNESS_AUTO = "auto"
CONF_NIGHT_BRIGHTNESS = "night_brightness"
CONF_NIGHT_START = "night_start"
CONF_NIGHT_END = "night_end"
NIGHT_BRIGHTNESS_SAME = "same"
CONF_SHOW_DATE = "show_date"
CONF_BASS = "bass"
CONF_TREBLE = "treble"
CONF_STEREO_XL = "stereo_xl"
CONF_VISUALIZATION = "visualization"
CONF_STORED_VOLUME = "stored_volume"
CONF_STORED_MUTED = "stored_muted"
CONF_STORED_POWER = "stored_power"
CONF_STORED_MUTED = "stored_muted"
# category for caching previous player state (bumped to invalidate old format)
CACHE_CATEGORY_PREV_STATE = 1

# a Squeezebox Radio and a Boom have six preset buttons; every other player gets ten presets
SIX_PRESET_MODELS = frozenset({"baby", "boom"})
# aioslimproto hands a device at most nine presets, so a held 0 key (preset 10) cannot be saved
DEVICE_PRESET_LIMIT = 9

DEFAULT_PLAYER_VOLUME = 20
DEFAULT_VISUALIZATION = SlimVisualisationType.NONE
# The size of a cover the image proxy serves to a player: the one players are handed elsewhere,
# so an app that shows the cover large gets a sharp one and a SqueezePlay scales it down itself.
PLAYER_ARTWORK_SIZE = 512

# Sample rates offered to a player, up to the MaxSampleRate it reports: 44.1 kHz and up, or the
# lower rates of slimproto's strm command for a player that cannot play 44.1 kHz.
SAMPLE_RATES = (44100, 48000, 88200, 96000, 176400, 192000)
LOW_SAMPLE_RATES = (8000, 11025, 12000, 16000, 22050, 24000, 32000)

# Players on Logitech firmware, which take the stream format only from the start command.
LOGITECH_FIRMWARE_DEVICE_TYPES = frozenset(
    {"squeezebox", "squeezebox2", "transporter", "receiver", "controller", "boom"}
)

STATE_MAP = {
    SlimPlayerState.BUFFERING: PlaybackState.PLAYING,
    SlimPlayerState.BUFFER_READY: PlaybackState.PLAYING,
    SlimPlayerState.PAUSED: PlaybackState.PAUSED,
    SlimPlayerState.PLAYING: PlaybackState.PLAYING,
    SlimPlayerState.STOPPED: PlaybackState.IDLE,
}

REPEATMODE_MAP = {RepeatMode.OFF: 0, RepeatMode.ONE: 1, RepeatMode.ALL: 2}
REPEATMODE_BY_LMS_VALUE = {str(value): mode for mode, value in REPEATMODE_MAP.items()}

CONF_ENTRY_DISPLAY = ConfigEntry(
    key=CONF_DISPLAY,
    type=ConfigEntryType.BOOLEAN,
    default_value=False,
    required=False,
    advanced=True,
)
CONF_ENTRY_CLOCK_12H = ConfigEntry(
    key=CONF_CLOCK_12H,
    type=ConfigEntryType.BOOLEAN,
    default_value=False,
    required=False,
    depends_on=CONF_DISPLAY,
)
CONF_ENTRY_BRIGHTNESS_ON = ConfigEntry(
    key=CONF_BRIGHTNESS_ON,
    type=ConfigEntryType.STRING,
    default_value=BRIGHTNESS_AUTO,
    options=[ConfigValueOption(x) for x in (BRIGHTNESS_AUTO, "5", "4", "3", "2", "1")],
    required=False,
    depends_on=CONF_DISPLAY,
)
CONF_ENTRY_BRIGHTNESS_OFF = ConfigEntry(
    key=CONF_BRIGHTNESS_OFF,
    type=ConfigEntryType.STRING,
    default_value=BRIGHTNESS_AUTO,
    options=[ConfigValueOption(x) for x in (BRIGHTNESS_AUTO, "5", "4", "3", "2", "1", "0")],
    required=False,
    depends_on=CONF_DISPLAY,
)
CONF_ENTRY_SHOW_DATE = ConfigEntry(
    key=CONF_SHOW_DATE,
    type=ConfigEntryType.BOOLEAN,
    default_value=False,
    required=False,
    depends_on=CONF_DISPLAY,
)
CONF_ENTRY_NIGHT_BRIGHTNESS = ConfigEntry(
    key=CONF_NIGHT_BRIGHTNESS,
    type=ConfigEntryType.STRING,
    default_value=NIGHT_BRIGHTNESS_SAME,
    options=[ConfigValueOption(x) for x in (NIGHT_BRIGHTNESS_SAME, "4", "3", "2", "1", "0")],
    required=False,
    depends_on=CONF_DISPLAY,
)
# every half hour, as "22:00"
_TIME_OPTIONS = [
    ConfigValueOption(
        f"{hour:02d}:{minute:02d}",
        title=f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}",
    )
    for hour in range(24)
    for minute in (0, 30)
]
CONF_ENTRY_NIGHT_START = ConfigEntry(
    key=CONF_NIGHT_START,
    type=ConfigEntryType.STRING,
    default_value="22:00",
    options=_TIME_OPTIONS,
    required=False,
    depends_on=CONF_DISPLAY,
)
CONF_ENTRY_NIGHT_END = ConfigEntry(
    key=CONF_NIGHT_END,
    type=ConfigEntryType.STRING,
    default_value="07:00",
    options=_TIME_OPTIONS,
    required=False,
    depends_on=CONF_DISPLAY,
)
# the tone controls of the audio chip of a Boom, with the limits LMS has for them
CONF_ENTRY_BASS = ConfigEntry(
    key=CONF_BASS,
    type=ConfigEntryType.INTEGER,
    range=(-23, 23),
    default_value=0,
    required=False,
)
CONF_ENTRY_TREBLE = ConfigEntry(
    key=CONF_TREBLE,
    type=ConfigEntryType.INTEGER,
    range=(-23, 23),
    default_value=0,
    required=False,
)
CONF_ENTRY_STEREO_XL = ConfigEntry(
    key=CONF_STEREO_XL,
    type=ConfigEntryType.STRING,
    default_value="0",
    options=[ConfigValueOption(x) for x in ("0", "1", "2", "3")],
    required=False,
)
CONF_ENTRY_VISUALIZATION = ConfigEntry(
    key=CONF_VISUALIZATION,
    type=ConfigEntryType.STRING,
    default_value=DEFAULT_VISUALIZATION.value,
    options=[
        ConfigValueOption(x.value, title=x.name.replace("_", " ").title())
        for x in SlimVisualisationType
    ],
    required=False,
    advanced=True,
    depends_on=CONF_DISPLAY,
)

# what a tap on a track in a list does: add it to the queue (the default, as in Music Assistant; a track in an album
# still plays the album from it), or as Lyrion's "Play Other Songs In Album" play it with the tracks after it in its
# album, playlist or podcast, or play only it
CONF_TRACK_SELECT = "track_select"
TRACK_SELECT_PLAY_ALL = "play_all"
TRACK_SELECT_PLAY = "play"
TRACK_SELECT_ADD = "add"
# the request parameters the browse handler passes the setting, and whether the queue is idle, to the lists in
TRACK_SELECT_KWARG = "_track_select"
QUEUE_IDLE_KWARG = "_queue_idle"
CONF_ENTRY_TRACK_SELECT = ConfigEntry(
    key=CONF_TRACK_SELECT,
    type=ConfigEntryType.STRING,
    default_value=TRACK_SELECT_ADD,
    options=[
        ConfigValueOption(TRACK_SELECT_ADD),
        ConfigValueOption(TRACK_SELECT_PLAY_ALL),
        ConfigValueOption(TRACK_SELECT_PLAY),
    ],
    required=False,
)

# the devices whose firmware Ralph Irving's community firmware replaces (Squeezebox Radio and Touch; the Controller is not
# a player): their player settings recommend it while they run Logitech's last firmware (7.x)
COMMUNITY_FIRMWARE_MODELS = frozenset({"baby", "fab4"})
COMMUNITY_FIRMWARE_FIRST_MAJOR = 8
