import subprocess
import sys


def test_starting_does_not_load_the_heavy_parts():
    """They're a good part of the app's memory, so they wait for the first link."""
    code = (
        "import sys, tapedeck.app; print([n for n in ('yt_dlp', 'ytmusicapi') if n in sys.modules])"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.strip() == "[]", result.stderr
