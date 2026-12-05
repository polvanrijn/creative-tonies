import configparser
import json
import logging
import os
import subprocess
import time
from functools import lru_cache
from pathlib import Path

from tonie_api.api import TonieAPI
from tqdm import tqdm

log = logging.getLogger(__name__)

CONFIG_PATH = Path("~/.tonies").expanduser()


def _credentials():
    username = os.environ.get("TONIES_USERNAME")
    password = os.environ.get("TONIES_PASSWORD")
    if username and password:
        return username, password

    parser = configparser.ConfigParser()
    parser.read(CONFIG_PATH)
    if not parser.has_section("user"):
        raise RuntimeError(
            f"No credentials found. Create {CONFIG_PATH} with a [user] section containing "
            "USERNAME and PASSWORD, or set TONIES_USERNAME / TONIES_PASSWORD."
        )
    user = parser["user"]
    return user["username"], user["password"]


@lru_cache(maxsize=1)
def get_tonie_api():
    logging.basicConfig(level=logging.INFO)
    return TonieAPI(*_credentials())


def get_creative_tonie(tonie_id):
    for tonie in get_tonie_api().get_all_creative_tonies():
        if tonie.id == tonie_id:
            return tonie
    raise ValueError(f"Tonie with ID {tonie_id} not found")


def list_tonies():
    for tonie in get_tonie_api().get_all_creative_tonies():
        minutes = tonie.secondsPresent / 60
        print(f"{tonie.id}: {tonie.name!r} ({tonie.chaptersPresent} chapters, {minutes:.0f} min)")


def resolve_tonie_id(tonie_name):
    tonies = get_tonie_api().get_all_creative_tonies()
    for tonie in tonies:
        if tonie.name == tonie_name:
            return tonie.id
    names = ", ".join(repr(t.name) for t in tonies)
    log.warning("Tonie %r not found. Available Creative-Tonies: %s", tonie_name, names)
    return None


def audio_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


def _check_limits(songs):
    """Fail early (before clearing the tonie!) if the songs don't fit on it."""
    config = get_tonie_api().get_config()
    total = sum(audio_duration(s) for s in songs)
    if len(songs) > config.maxChapters:
        raise ValueError(f"{len(songs)} songs, but a Creative-Tonie holds at most {config.maxChapters} chapters")
    if total > config.maxSeconds:
        raise ValueError(
            f"Songs are {total / 60:.1f} min long, but a Creative-Tonie holds at most "
            f"{config.maxSeconds / 60:.0f} min. Remove some songs."
        )
    too_big = [s.name for s in songs if s.stat().st_size > config.maxBytes]
    if too_big:
        raise ValueError(f"Files larger than {config.maxBytes} bytes: {too_big}")
    print(f"{len(songs)} songs, {total / 60:.1f} of {config.maxSeconds / 60:.0f} min")


def upload_folder(folder, tonie_id, sort=True, timeout=600):
    """Replace the content of a Creative-Tonie with all MP3s in ``folder``.

    Songs are uploaded in alphabetical order (use zero-padded prefixes like
    ``001_``). Afterwards we wait for the Toniecloud to finish transcoding and put
    the chapters in that same order.
    """
    api = get_tonie_api()
    songs = sorted(Path(folder).glob("*.mp3"))
    if not songs:
        raise ValueError(f"No MP3 files found in {folder}")
    tonie = get_creative_tonie(tonie_id)
    _check_limits(songs)

    api.clear_all_chapter_of_tonie(tonie)
    for song in tqdm(songs, desc=f"Uploading to {tonie.name}", unit="song"):
        api.upload_file_to_tonie(tonie, song, song.stem)
    print("Upload complete...")

    if sort:
        titles = [s.stem for s in songs]
        if wait_for_transcoding(tonie_id, timeout=timeout):
            sort_tonie(tonie_id, order=titles)
        else:
            print("Transcoding still running, run `python cli.py sort` later to sort the chapters.")


def wait_for_transcoding(tonie_id, timeout=600, interval=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        tonie = get_creative_tonie(tonie_id)
        if not tonie.transcoding and not any(c.transcoding for c in tonie.chapters):
            return True
        print("Waiting for the Toniecloud to finish transcoding...")
        time.sleep(interval)
    return False


def sort_tonie(tonie_id, order=None):
    """Sort the chapters of a tonie by ``order`` (list of titles) or alphabetically."""
    tonie = get_creative_tonie(tonie_id)
    if order:
        rank = {title: i for i, title in enumerate(order)}
        chapters = sorted(tonie.chapters, key=lambda c: (rank.get(c.title, len(rank)), c.title))
    else:
        chapters = sorted(tonie.chapters, key=lambda c: c.title)
    get_tonie_api().sort_chapter_of_tonie(tonie, chapters)
    print(f"Sorted {tonie.name}")


def sort_all_tonies():
    for tonie in get_tonie_api().get_all_creative_tonies():
        sort_tonie(tonie.id)


if __name__ == "__main__":
    list_tonies()
