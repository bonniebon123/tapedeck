# Tapedeck

A small desktop app for saving videos and audio from YouTube, TikTok and Instagram, and
music from Spotify links. Paste a link, pick a format and quality, and choose where it goes.
[yt-dlp](https://github.com/yt-dlp/yt-dlp) does the downloading.

![The Tapedeck window](docs/screenshot.jpg)

- **Video** as MP4, MKV, WebM, MOV or AVI, at any resolution the video has
- **Audio** as MP3, M4A, Opus, OGG, FLAC or WAV, up to the best quality available
- **Places** to save to, including "the most recent folder inside this one", which is
  worked out again for every download
- Playlists, several downloads at once, cover art and chapters

## Sites

| Links from | What you get |
| --- | --- |
| YouTube | Videos, Shorts, playlists and channels |
| TikTok | Videos, without the watermark when TikTok offers that |
| Instagram | Reels and videos in public posts. Some posts need an account, see below |
| Spotify | Songs, albums and playlists, as audio found on YouTube |

**Spotify's own audio is copy-protected, and Tapedeck doesn't download it.** It reads the song
list from the link, finds each song on YouTube by title, artist and length, and adds
Spotify's titles, artists and cover. Songs without a close match are skipped. Check anything
important, since a match can still be a different version. Only public links work, and only
the first 100 songs of a playlist can be read.

**When a post needs an account,** choose your browser under Settings, Sign-in. Tapedeck then
uses the sign-ins from that browser. On Windows this works reliably with Firefox only. It's
off by default. Sites can limit accounts that download a lot, so go easy.

Most other [sites yt-dlp knows](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)
work too.

## Install

Tapedeck needs [ffmpeg](https://ffmpeg.org/download.html). On Windows, that's one command:

```
winget install ffmpeg
```

### Windows

Download `Tapedeck.exe` from the [latest release](../../releases/latest) and double-click it.
It's a single file you can keep anywhere. It isn't signed, so Windows may say it protected
your PC. Choose **More info**, then **Run anyway**.

To build it yourself, install [Python](https://www.python.org/downloads/) 3.11 or newer,
download or clone this repository, and double-click `build.bat`. It makes
`dist\Tapedeck.exe`.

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

These sites change often, and yt-dlp keeps up with them. Updating usually fixes things.
On Windows, get the newest release, or run `build.bat` again for an exe with the latest
yt-dlp. Elsewhere:

```
.venv/bin/pip install -U "yt-dlp[default,deno,curl-cffi]"
```

## Make it yours

Everyday options are under **Settings**. For the rest, choose **Open config folder** there
(it's `.tapedeck` in your home folder) and edit these files while the app is closed:

**`theme.css`** has the colours, font, spacing and corner size, ready to uncomment. Any other
CSS you add works too.

**`settings.json`** has everything else. Its `ytdlp` entry takes any
[yt-dlp option](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/YoutubeDL.py) by its
Python name. This limits the speed to 2 MB/s and goes through a proxy:

```json
"ytdlp": {
  "ratelimit": 2000000,
  "proxy": "socks5://127.0.0.1:1080"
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
| `tapedeck/spotify.py` | Reading Spotify links and matching songs on YouTube |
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

[MIT](LICENSE). Only download what you have the right to, and respect each site's terms and
the people who make things.
