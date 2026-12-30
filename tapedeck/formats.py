"""Every format the app offers, and the yt-dlp options each one needs.

To add a format, add an entry to VIDEO or AUDIO. The interface builds itself
from these tables.
"""

from dataclasses import dataclass, field

BEST = 0


@dataclass(frozen=True)
class VideoFormat:
    label: str
    prefer: tuple[str, ...] = ()  # codecs to favour once resolution is settled
    select: str = "bv*+ba/b"
    reencode: bool = False  # convert the streams rather than just repackaging them
    encoder_args: tuple[str, ...] = ()
    thumbnail: bool = True
    note: str = ""


@dataclass(frozen=True)
class AudioFormat:
    label: str
    codec: str
    lossless: bool = False
    # Sites already serve this codec, so the file is copied instead of
    # re-encoded and quality is decided by which source stream gets picked.
    native: bool = False
    thumbnail: bool = True
    note: str = ""


VIDEO = {
    "mp4": VideoFormat("MP4", prefer=("vcodec:h264", "acodec:aac")),
    "mkv": VideoFormat("MKV"),
    "webm": VideoFormat(
        "WebM",
        select="bv*[ext=webm]+ba[ext=webm]/b[ext=webm]/bv*+ba/b",
        reencode=True,  # skipped by yt-dlp when the download is WebM already
        thumbnail=False,
    ),
    "mov": VideoFormat(
        "MOV",
        prefer=("vcodec:h264", "acodec:aac"),
        reencode=True,
        encoder_args=("-crf", "18", "-pix_fmt", "yuv420p", "-b:a", "192k"),
        note="Has to convert, so this one's slower",
    ),
    "avi": VideoFormat(
        "AVI",
        prefer=("vcodec:h264", "acodec:aac"),
        reencode=True,
        encoder_args=("-q:v", "3", "-b:a", "192k"),
        thumbnail=False,
        note="Has to convert, so this one's slower",
    ),
}

AUDIO = {
    "mp3": AudioFormat("MP3", "mp3"),
    "m4a": AudioFormat("M4A", "m4a", native=True),
    "opus": AudioFormat("Opus", "opus", native=True),
    "ogg": AudioFormat("OGG", "vorbis"),
    "flac": AudioFormat(
        "FLAC",
        "flac",
        lossless=True,
        note="Won't sound better than Opus, the source is already compressed",
    ),
    "wav": AudioFormat(
        "WAV",
        "wav",
        lossless=True,
        thumbnail=False,
        note="Won't sound better than Opus, the source is already compressed",
    ),
}

# Offered before a link has been looked up. After that the list comes from the video.
RESOLUTIONS = (4320, 2160, 1440, 1080, 720, 480, 360, 240, 144)
BITRATES = (320, 256, 192, 128, 96, 64)


@dataclass(frozen=True)
class Choice:
    kind: str  # "video" or "audio"
    format: str
    quality: int = BEST  # vertical resolution for video, kbps for audio

    def __post_init__(self):
        table = {"video": VIDEO, "audio": AUDIO}.get(self.kind)
        if table is None or self.format not in table:
            raise ValueError(f"Unknown format: {self.kind} {self.format}")


@dataclass
class Extras:
    metadata: bool = True
    thumbnail: bool = True
    overrides: dict = field(default_factory=dict)  # raw yt-dlp options, applied last


def ytdlp_options(choice: Choice, extras: Extras) -> dict:
    build = _video_options if choice.kind == "video" else _audio_options
    options, takes_thumbnail = build(choice)

    if extras.metadata:
        options["postprocessors"].append({"key": "FFmpegMetadata", "add_chapters": True})
    if extras.thumbnail and takes_thumbnail:
        options["writethumbnail"] = True
        options["postprocessors"].append({"key": "EmbedThumbnail"})

    return options | extras.overrides


def _video_options(choice: Choice) -> tuple[dict, bool]:
    fmt = VIDEO[choice.format]
    resolution = "res" if choice.quality == BEST else f"res:{choice.quality}"
    converter = "FFmpegVideoConvertor" if fmt.reencode else "FFmpegVideoRemuxer"
    options = {
        "format": fmt.select,
        "format_sort": [resolution, "fps", *fmt.prefer],
        # MKV holds any codec, so it's the fallback before converting.
        "merge_output_format": "webm/mkv" if choice.format == "webm" else "mp4/mkv",
        "postprocessors": [{"key": converter, "preferedformat": choice.format}],
    }
    if choice.format == "mkv":
        options["merge_output_format"] = "mkv"
    if fmt.encoder_args:
        options["postprocessor_args"] = {"videoconvertor": list(fmt.encoder_args)}
    return options, fmt.thumbnail


def _audio_options(choice: Choice) -> tuple[dict, bool]:
    fmt = AUDIO[choice.format]
    extract = {"key": "FFmpegExtractAudio", "preferredcodec": fmt.codec}
    if not fmt.lossless:
        extract["preferredquality"] = str(choice.quality)  # 0 is best for yt-dlp too

    # TikTok's "audio" stream is the whole original song, not the sound of the clip.
    options = {"format": "ba[format_id!=audio]/b/ba", "postprocessors": [extract]}
    if fmt.native:
        codec = "aac" if fmt.codec == "m4a" else fmt.codec
        limit = [] if choice.quality == BEST else [f"abr:{choice.quality}"]
        options["format_sort"] = [f"acodec:{codec}", *limit]
    return options, fmt.thumbnail
