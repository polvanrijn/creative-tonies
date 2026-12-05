import os.path
import shutil
from typing import List

import yt_dlp
from tqdm import tqdm

ydl_opts = {
    'format': 'bestaudio/best',
    'postprocessors': [{
        'key': 'FFmpegExtractAudio',
        'preferredcodec': 'mp3',
        'preferredquality': '192',
    }],
    'abort_on_unavailable_fragments': False,
    'ignoreerrors': True,
    # Avoid characters that confuse the file system (e.g. ':' or '?' in titles)
    'windowsfilenames': True,
}


def _make_output_dir(folder: str):
    output_dir = f"albums/{folder}"
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    return output_dir


def _playlist_url(playlist: str):
    """Accept either a playlist ID or a full playlist URL."""
    if playlist.startswith("http"):
        return playlist
    return f'https://www.youtube.com/playlist?list={playlist}'


def download_urls(urls: List, tonie_name: str):
    output_dir = _make_output_dir(tonie_name)
    for i, url in tqdm(enumerate(urls), total=len(urls), desc="Downloading"):
        number = str(i + 1).zfill(3)
        options = {
            **ydl_opts,
            'noplaylist': True,
            'outtmpl': f'{output_dir}/{number}_%(title)s.%(ext)s',
        }
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
    _warn_missing(output_dir, len(urls))
    return output_dir


def _warn_missing(output_dir: str, expected: int):
    found = len([f for f in os.listdir(output_dir) if f.endswith(".mp3")])
    if found < expected:
        print(f"WARNING: only {found} of {expected} songs were downloaded to {output_dir} "
              f"(unavailable videos, or try `pip install -U \"yt-dlp[default]\"`)")


def download_playlist(playlist: str, tonie_name: str):
    output_dir = _make_output_dir(tonie_name)
    options = {
        **ydl_opts,
        'outtmpl': f'{output_dir}/%(playlist_index)03d_%(title)s.%(ext)s',
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.download([_playlist_url(playlist)])
    return output_dir
