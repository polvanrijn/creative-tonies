# Creative-Tonies downloader
## Kreativ-Tonies Downloader

Tonies are amazing toys for kids, but the interface to upload songs is pretty terrible.

### Description
This little script allows parents to:
- Upload a folder of songs to a Creative-Tonie (use zero-padding for numbering, e.g. `001-song1.mp3`)
- Download YouTube playlists or a list of YouTube URLs to a folder
- Normalise the loudness of all songs (EBU R128, two-pass `loudnorm`), so every song sounds equally loud,
  and trim silence at the start and end
- Set up several tonies at once from a small config file

### Installation
1. Install [ffmpeg](https://ffmpeg.org/download.html) (`brew install ffmpeg` / `sudo apt install ffmpeg`)
2. Python 3.11 or newer
3. Recommended for YouTube: install [Deno](https://deno.com/) (`brew install deno`). yt-dlp needs a JavaScript runtime to download from YouTube reliably.
4. Install the Python packages:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

YouTube changes often. If downloads fail, first update yt-dlp: `pip install -U "yt-dlp[default]"`.

### Credentials
Create the file `~/.tonies` with:
```
[user]
USERNAME = <your_email>
PASSWORD = <your_password>
```
Or set the `TONIES_USERNAME` and `TONIES_PASSWORD` environment variables instead.

### Preparing a new Creative-Tonie
1. Put the new Creative-Tonie on the Toniebox, so it gets linked to your account
2. Go to https://my.tonies.com/creative-tonies (or open the Tonies app)
3. Give the tonie a short, unique name, e.g. "Bedtime"
4. Check that the script can see it: `python cli.py list`

### Usage (command line)
```bash
python cli.py list                                                     # show your Creative-Tonies
python cli.py youtube --tonie "Bedtime" --playlist PLmR3bjwQNCDfW7DcheXqKe_99CbHBkkjt
python cli.py youtube --tonie "Party" --url https://www.youtube.com/watch?v=4g9b3iARhSg --url https://...
python cli.py upload --tonie "Audiobook" ~/Music/my-audiobook           # local folder (mp3/m4a/flac/wav/...)
python cli.py normalize albums/Bedtime --lufs -18                     # only normalise, don't upload
python cli.py sort --tonie "Bedtime"                                  # sort chapters alphabetically
```

What happens with `youtube` / `upload`:
1. The songs are downloaded to `albums/<tonie name>/` (if that folder already exists it is re-used; pass `--overwrite` to download again)
2. Every song is normalised to -16 LUFS and converted to MP3. Already normalised files are skipped, so running it again is cheap
3. The script checks that everything fits on the tonie (max. 99 chapters / 90 minutes) *before* removing anything
4. All chapters on the tonie are **replaced** by the new songs
5. It waits for the Toniecloud to finish transcoding and sorts the chapters in file-name order

### Setting up several tonies at once
Copy `tonies.example.toml` to `tonies.toml`, edit it, then run:
```bash
python cli.py sync                     # all tonies in tonies.toml
python cli.py sync --only "Bedtime"    # just one
```

### Python API
```python
from normalize import normalize_folder
from tonies import upload_folder, resolve_tonie_id
from youtube import download_urls, download_playlist

tonie_id = resolve_tonie_id("My tonie")
output_dir = download_urls(["https://www.youtube.com/watch?v=4g9b3iARhSg"], "My tonie")
# or: output_dir = download_playlist("PLmR3bjwQNCDfW7DcheXqKe_99CbHBkkjt", "My tonie")
normalize_folder(output_dir)          # target_lufs=-16, trim_silence=True
upload_folder(output_dir, tonie_id)   # also waits for transcoding and sorts

# high-level
from process import download_and_upload
download_and_upload(playlist_id="PLmR3bjwQNCDfW7DcheXqKe_99CbHBkkjt", tonie_name="My tonie")
download_and_upload(folder="~/Music/audiobook", tonie_name="Audiobook")
```

### TODO
- [ ] Make a little pypi package

### Contributing
Feel free to open a PR if you want to contribute!

### License
MIT
