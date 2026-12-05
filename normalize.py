"""Loudness normalisation for Creative-Tonie audio.

Uses ffmpeg's EBU R128 ``loudnorm`` filter in two passes: the first pass measures
each song, the second applies a precise, linear gain so every song ends up at the
same perceived loudness, without clipping and without squashing the dynamics.

Compared to plain peak normalisation (scaling to the loudest sample), this matches
how loud songs *sound*, so kids don't have to grab the volume ear between tracks.
"""
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tqdm import tqdm

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wav", ".webm"}

# Marker written into the ID3 comment, so we never re-encode a file twice.
NORMALIZED_TAG = "creative-tonies-normalized"

# -16 LUFS is the usual target for mobile/podcast playback and leaves headroom for
# the small Toniebox speaker. Lower (e.g. -18) is quieter, higher (-14) is louder.
DEFAULT_TARGET_LUFS = -16.0
DEFAULT_TRUE_PEAK = -1.5
DEFAULT_LRA = 11.0

# Silence (below -50 dB, longer than 0.3 s) at the start and end of a song is trimmed.
SILENCE_THRESHOLD = "-50dB"
SILENCE_MIN_DURATION = 0.3
# Keep a little bit of the silence so songs don't start/stop abruptly.
KEEP_START, KEEP_END = 0.1, 0.5


def _require_ffmpeg():
    for binary in ("ffmpeg", "ffprobe"):
        if shutil.which(binary) is None:
            raise RuntimeError(f"`{binary}` was not found. Please install ffmpeg: https://ffmpeg.org/download.html")


def _comment_tag(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of", "json", str(path)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    try:
        return json.loads(result.stdout).get("format", {}).get("tags", {}).get("comment", "")
    except json.JSONDecodeError:
        return ""


def is_normalized(path):
    return NORMALIZED_TAG in _comment_tag(path)


def _duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    try:
        return float(json.loads(result.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        return None


def _parse_silences(stderr):
    """Return a list of [start, end] silences reported by ffmpeg's silencedetect (end may be None)."""
    silences = []
    for line in stderr.splitlines():
        if "silence_start:" in line:
            silences.append([float(line.split("silence_start:")[1].split()[0]), None])
        elif "silence_end:" in line and silences:
            silences[-1][1] = float(line.split("silence_end:")[1].split()[0])
    return silences


def _trim_range(silences, duration):
    """Work out which part of the song to keep, based on leading/trailing silence."""
    start, end = 0.0, None
    if silences and silences[0][0] <= 0.05 and silences[0][1] is not None:
        start = max(0.0, silences[0][1] - KEEP_START)
    if silences and duration:
        last_start, last_end = silences[-1]
        if (last_end is None or last_end >= duration - 0.05) and last_start > start:
            end = min(duration, last_start + KEEP_END)
    return start, end


def _measure(path, target_lufs, true_peak, lra, detect_silence):
    """First pass: measure loudness (and optionally find leading/trailing silence)."""
    af = f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:print_format=json"
    if detect_silence:
        af = f"silencedetect=n={SILENCE_THRESHOLD}:d={SILENCE_MIN_DURATION},{af}"
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path), "-af", af, "-f", "null", "-"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed to analyse {path}:\n{result.stderr[-2000:]}")
    # The JSON block is the last {...} in stderr
    stderr = result.stderr
    stats = json.loads(stderr[stderr.rindex("{"): stderr.rindex("}") + 1])
    silences = _parse_silences(stderr) if detect_silence else []
    return stats, silences


def normalize_file(
    src,
    dst=None,
    target_lufs=DEFAULT_TARGET_LUFS,
    true_peak=DEFAULT_TRUE_PEAK,
    lra=DEFAULT_LRA,
    trim_silence=True,
    bitrate="192k",
    force=False,
):
    """Normalise ``src`` to ``target_lufs`` and write an MP3 to ``dst``.

    If ``dst`` is omitted, the result replaces ``src`` (with an ``.mp3`` extension).
    Returns the path of the written file.
    """
    _require_ffmpeg()
    src = Path(src)
    dst = Path(dst) if dst else src.with_suffix(".mp3")

    if not force and src.suffix.lower() == ".mp3" and is_normalized(src):
        if src != dst:
            shutil.copyfile(src, dst)
        return dst

    m, silences = _measure(src, target_lufs, true_peak, lra, detect_silence=trim_silence)
    pre_filter = ""
    if trim_silence:
        start, end = _trim_range(silences, _duration(src))
        if start > 0 or end is not None:
            pre_filter = f"atrim=start={start:.3f}" + (f":end={end:.3f}" if end is not None else "")
            pre_filter += ",asetpts=PTS-STARTPTS"

    if m.get("input_i") in (None, "-inf") or float(m["input_i"]) < -70:
        # Silent / nearly silent file: loudnorm can't do anything sensible.
        loudnorm = f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}"
    else:
        loudnorm = (
            f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}"
            f":measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']}:linear=true"
        )
    af = f"{pre_filter},{loudnorm}" if pre_filter else loudnorm

    # Write to a temp file in the same folder, then atomically replace the target.
    fd, tmp = tempfile.mkstemp(suffix=".mp3", dir=dst.parent)
    os.close(fd)
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-y", "-i", str(src),
                "-af", af,
                "-ar", "44100",  # loudnorm upsamples to 192 kHz internally
                "-map", "0:a:0", "-map_metadata", "0",
                "-metadata", f"comment={NORMALIZED_TAG} I={target_lufs}",
                "-c:a", "libmp3lame", "-b:a", bitrate,
                tmp,
            ],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg failed to normalise {src}:\n{result.stderr[-2000:]}")
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    if dst != src and dst.with_suffix("") == src.with_suffix(""):
        # e.g. song.m4a -> song.mp3: drop the original so the folder only holds MP3s
        src.unlink()
    return dst


def audio_files(folder):
    return sorted(p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS)


def normalize_folder(folder, workers=None, **kwargs):
    """Normalise every audio file in ``folder`` in place (converting to MP3).

    Already normalised files are skipped, so it is safe to run this repeatedly.
    Extra keyword arguments are passed to :func:`normalize_file`.
    """
    _require_ffmpeg()
    files = audio_files(folder)
    workers = workers or min(4, os.cpu_count() or 1)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(normalize_file, f, **kwargs) for f in files]
        for future in tqdm(futures, desc="Normalising", unit="song"):
            future.result()


def normalize_loudness(audio_file, new_path, **kwargs):
    """Backwards compatible alias for :func:`normalize_file`."""
    return normalize_file(audio_file, new_path, **kwargs)
