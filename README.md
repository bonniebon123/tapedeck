# Tapedeck

A small desktop app for saving YouTube videos and audio. Paste a link, pick a format and
quality, and choose where it goes. [yt-dlp](https://github.com/yt-dlp/yt-dlp) does the
downloading.

![The Tapedeck window](docs/screenshot.jpg)

- **Video** as MP4, MKV, WebM, MOV or AVI, at any resolution the video has
- **Audio** as MP3, M4A, Opus, OGG, FLAC or WAV, up to the best quality available
- **Places** to save to, including "the most recent folder inside this one", which is
  worked out again for every download
- Playlists, several downloads at once, cover art and chapters

## Install

Tapedeck needs [ffmpeg](https://ffmpeg.org/download.html). On Windows, that's one command:

```
winget install ffmpeg
```

### Windows

Install [Python](https://www.python.org/downloads/) 3.11 or newer, download or clone this
repository, and double-click `build.bat`. It makes `dist\Tapedeck.exe`, a single file you can
keep anywhere. Python isn't needed to run it.

### macOS and Linux

With Python 3.11 or newer:

```
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/tapedeck
```

Linux also needs a GTK or Qt web view. See the
[pywebview instructions](https://pywebview.flowrl.com/guide/installation.html).
Tapedeck is developed on Windows, so reports from other systems are welcome.

### When downloads stop working

YouTube changes often, and yt-dlp keeps up with it. Updating usually fixes things.
On Windows, run `build.bat` again to get an exe with the latest version. Elsewhere:

```
.venv/bin/pip install -U "yt-dlp[default,deno]"
```

## Make it yours

Everyday options are under **Settings**. For the rest, choose **Open config folder** there
(it's `.tapedeck` in your home folder) and edit these files while the app is closed:

**`theme.css`** has the colours, font, spacing and corner size, ready to uncomment. Any other
CSS you add works too.

**`settings.json`** has everything else. Its `ytdlp` entry takes any
[yt-dlp option](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/YoutubeDL.py) by its
Python name. This limits the speed to 2 MB/s and uses your Firefox login:

```json
"ytdlp": {
  "ratelimit": 2000000,
  "cookiesfrombrowser": ["firefox"]
}
```

File names follow yt-dlp's
[output template](https://github.com/yt-dlp/yt-dlp#output-template). Slashes make folders, so
`%(channel)s/%(title)s.%(ext)s` sorts videos by channel.

## Good to know

- MP4 above 1080p uses AV1 or VP9, because that's all YouTube offers at those sizes. Some
  older players and editors can't open them. MOV is converted to H.264, which nearly
  everything can.
- YouTube's audio is already compressed, at roughly 130 to 160 kbps. FLAC, WAV and high
  bitrates avoid losing more, but can't add detail.
- A link to a video inside a playlist downloads that video. To get all of them, use the
  link to the playlist itself.

## Code

| File | What's in it |
| --- | --- |
| `tapedeck/app.py` | The window and the functions the page can call |
| `tapedeck/downloads.py` | Looking up links and the download queue |
| `tapedeck/formats.py` | Every format and its yt-dlp options. Add new ones here |
| `tapedeck/places.py` | Folders and finding the most recent one |
| `tapedeck/settings.py` | Loading, checking and saving settings |
| `Tapedeck.spec` | How the Windows exe is put together |
| `tapedeck/ui/` | The interface, in plain HTML, CSS and JavaScript with no build step |

To run the checks:

```
pip install -e .[dev]
ruff check .
pytest
```

## License

[MIT](LICENSE). Only download what you have the right to, and respect YouTube's terms and
the people who make the videos.
