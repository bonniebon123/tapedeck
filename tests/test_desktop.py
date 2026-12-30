import pytest

from tapedeck.desktop import LINKS, moved

WINDOW, SMALLEST = [100, 100, 500, 700], (380, 460)


@pytest.mark.parametrize(
    ("edge", "by", "result"),
    [
        ("", (30, -20), [130, 80, 500, 700]),
        ("se", (30, 20), [100, 100, 530, 720]),
        ("nw", (30, 20), [130, 120, 470, 680]),
        ("e", (-900, 50), [100, 100, 380, 700]),
        ("w", (900, 0), [220, 100, 380, 700]),
        ("n", (0, 900), [100, 340, 500, 460]),
    ],
)
def test_dragging_edges_keeps_the_other_side_still(edge, by, result):
    assert moved(WINDOW, edge, *by, SMALLEST) == result


@pytest.mark.parametrize(
    ("text", "offered"),
    [
        ("https://www.youtube.com/watch?v=abc", True),
        ("https://youtu.be/abc", True),
        ("https://vm.tiktok.com/abc/", True),
        ("https://open.spotify.com/track/abc", True),
        ("https://notyoutube.com/watch", False),
        ("https://example.com/?u=https://youtu.be/abc", False),
        ("look at https://youtu.be/abc", False),
    ],
)
def test_only_links_to_known_sites_are_offered(text, offered):
    assert bool(LINKS.fullmatch(text)) == offered
