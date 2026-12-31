# Tapedeck - video and music downloader for Windows

Download YouTube, TikTok and Instagram videos as MP4 or MP3, and songs from Spotify links. It's a
simple GUI for [yt-dlp](https://github.com/yt-dlp/yt-dlp), so no command line.

I edit videos, and it keeps getting harder to find a downloader that's easy to use, so I made this
one. It's free, with no ads, accounts or tracking.

![Tapedeck downloading a YouTube video as MP4](docs/screenshot.jpg)

- MP4, MKV, WebM, MOV, AVI, any resolution the video has, including 4K
- MP3, M4A, Opus, OGG, FLAC, WAV
- whole YouTube playlists and channels
- YouTube search
- presets, history, retry
- can save to the newest folder inside another folder, if you make a new one for every project
- built-in player
- ffmpeg is included, and yt-dlp can be updated from the settings
- themes, custom backgrounds, movable buttons
- mini mode and always on top

[Most other sites yt-dlp supports](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)
work too.

## Download for Windows

Get the setup exe from [releases](../../releases/latest). If you don't want to install anything,
get the zip, unpack it and run `Tapedeck.exe`.

Windows will probably show a "Windows protected your PC" popup because the exe isn't signed.
Click More info, then Run anyway.

## Spotify songs and playlists

This doesn't download audio from Spotify or get around its copy protection. It gets the song names
from the link and downloads them from YouTube, then adds the Spotify title, artist and cover.

It sometimes picks the wrong version of a song. Click "Check songs" before downloading to see what
it picked and change it. Songs it can't find are skipped.

Playlist links only give the first 100 songs, and private playlists don't work. To get around
that, select the songs in the Spotify desktop app, Ctrl+C, and paste into Tapedeck. Works for
Liked Songs too.

## Instagram and private stuff

Some posts only load if you're logged in. Pick your browser under Cookies in the settings and it
uses the login from there. On Windows only Firefox really works for this. Don't download
hundreds of things with it, your account can get limited.

## Customizing

Everything is in the Customize tab. You can use an image, GIF or video as the background, change
colors, fonts and roundness, rename buttons, and drag things around with "Edit layout". Themes can
be exported and sent to someone else.

If you make it unreadable, Ctrl+Alt+R resets it. There's an "Old UI" switch in the settings if you
want the plain version.

For custom CSS, click "Open config folder" in the settings and edit `theme.css`. In the same folder
is `settings.json`, where you can pass any
[yt-dlp option](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/YoutubeDL.py), for example a
speed limit:

```json
"ytdlp": { "ratelimit": 2000000 }
```

Close the app before editing it.

## Problems

**Downloads stopped working:** update yt-dlp in the settings. Sites change stuff all the time.

**MP4 won't open in my editor:** YouTube doesn't have H.264 above 1080p, so 1440p and 4K are AV1 or
VP9. Use MOV, it converts to H.264.

**FLAC doesn't sound better:** YouTube audio is about 130-160 kbps to begin with.

**It only got one video from a playlist:** use the link of the playlist, not of a video in it.

## Running from source

Needs Python 3.11+. On Windows run `build.bat`, the exe ends up in `dist`.

On Mac or Linux (not tested, and there's no tray icon or notifications) you also need ffmpeg:

```
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/tapedeck
```

Linux needs GTK or Qt for the window, see the
[pywebview docs](https://pywebview.flowrl.com/guide/installation.html).

Tests: `pip install -e .[dev]`, then `pytest`.

The UI is plain HTML/CSS/JS in `tapedeck/ui`. Formats are in `tapedeck/formats.py` if you want to
add one.

## License

[MIT](LICENSE). The Windows build includes ffmpeg and some other GPL stuff, so that one is GPLv3.
[List](tapedeck/licenses/third-party.txt)
