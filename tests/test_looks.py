import json
import zipfile

import pytest

from tapedeck.looks import FIELDS, READY_MADE, ZONES, LookError, Looks, clean


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path / "config"))
    return tmp_path / "config"


@pytest.fixture
def picture(tmp_path):
    path = tmp_path / "Holiday.PNG"
    path.write_bytes(b"pretend picture")
    return path


def test_defaults_are_valid():
    assert all(field.accepts(field.default) for field in FIELDS.values())
    for look in READY_MADE.values():
        assert clean(look) == clean({}) | look


def test_the_look_survives_a_restart():
    looks = Looks()
    looks.use(clean({}) | {"accent": "#123456", "texts": {"start": "Go"}, "hidden": ["paste"]})
    again = Looks().current
    assert (again["accent"], again["texts"], again["hidden"]) == (
        "#123456",
        {"start": "Go"},
        ["paste"],
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"accent": "red; } body { display: none"},
        {"font": 'x"; } * { color: red'},
        {"text_size": 900},
        {"text_size": True},
        {"image": "../../settings.json"},
        {"texts": {"start": 5, "Bad key!": "x"}},
        {"layout": {"footer": ["kind", "tab-search", None], "nowhere": ["pin"]}},
        [],
    ],
)
def test_nonsense_falls_back_to_the_defaults(bad):
    assert clean(bad) == clean({})


def test_the_way_back_cannot_be_hidden():
    hidden = ["close", "tab-customize", "nonsense", 7, "paste"]
    assert clean({"hidden": hidden})["hidden"] == ["paste"]
    assert clean({"hidden": []})["hidden"] == []


def test_every_item_ends_up_somewhere_exactly_once():
    layout = clean({"layout": {"footer": ["pin", "pin", "start"], "tabs": ["tab-history"]}})[
        "layout"
    ]
    everything = sorted(item for _, items in ZONES.values() for item in items)
    assert sorted(item for items in layout.values() for item in items) == everything
    assert [item for item in layout["footer"] if item != "open-folder"] == ["pin", "start"]


def test_shared_looks_bring_their_background(tmp_path, picture, monkeypatch):
    looks = Looks()
    name = looks.add_background(picture)
    looks.export("Sea", clean({"image": name, "accent": "#00aabb"}), tmp_path / "sea.tapedecktheme")

    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path / "friend"))
    friend = Looks()
    look = friend.read_file(tmp_path / "sea.tapedecktheme")["look"]
    assert look["accent"] == "#00aabb"
    assert friend.background(look["image"]).read_bytes() == b"pretend picture"
    assert friend.read_file(tmp_path / "sea.tapedecktheme")["name"] == "Sea 2"


def test_shared_looks_cant_write_elsewhere(tmp_path):
    path = tmp_path / "bad.tapedecktheme"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("look.json", json.dumps({"look": {"image": "../evil.png"}}))
        archive.writestr("../evil.png", "x")
    assert Looks().read_file(path)["look"]["image"] == ""
    assert not list(tmp_path.rglob("evil.png"))


@pytest.mark.parametrize("content", [b"not a zip", b""])
def test_damaged_looks_are_explained(tmp_path, content):
    path = tmp_path / "bad.tapedecktheme"
    path.write_bytes(content)
    with pytest.raises(LookError, match="not a Tapedeck theme"):
        Looks().read_file(path)


def test_only_pictures_and_videos_can_be_backgrounds(tmp_path):
    path = tmp_path / "page.html"
    path.write_text("x")
    with pytest.raises(LookError):
        Looks().add_background(path)


def test_unused_backgrounds_are_cleared_at_the_next_start(picture, tmp_path):
    looks = Looks()
    used, other = looks.add_background(picture), tmp_path / "other.gif"
    other.write_bytes(b"other")
    unused = looks.add_background(other)
    looks.save_as("Kept", clean({"image": used}))
    again = Looks()
    assert again.background(used) and not again.background(unused)


def test_a_broken_file_is_kept(config):
    config.mkdir()
    (config / "looks.json").write_text("{ oops")
    assert Looks().current == clean({})
    assert (config / "looks.broken.json").exists()


def test_saving_under_the_same_name_replaces():
    looks = Looks()
    looks.save_as("Mine", {})
    assert [e["name"] for e in looks.save_as(" mine ", {"accent": "#111111"})] == ["mine"]
    assert looks.remove("mine") == []
