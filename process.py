import os


def download_and_upload(playlist_id=None, urls=None, tonie_name=None, overwrite=False, folder=None):
    """Download songs (or use a local folder), normalise them and upload them to a Creative-Tonie.

    - ``playlist_id``: a YouTube playlist ID or URL
    - ``urls``: a list of YouTube video URLs
    - ``folder``: a local folder with audio files (instead of downloading)
    - ``overwrite``: re-download even if ``albums/<tonie_name>`` already exists
    """
    from normalize import normalize_folder
    from tonies import upload_folder, resolve_tonie_id
    from youtube import download_playlist, download_urls

    tonie_id = resolve_tonie_id(tonie_name)
    assert tonie_id, f"Tonie with name {tonie_name!r} not found"

    if folder:
        output_dir = os.path.expanduser(folder)
    else:
        output_dir = f"albums/{tonie_name}"
        if os.path.exists(output_dir) and not overwrite:
            print(f"Folder {output_dir} already exists, re-using it (set overwrite=True to download again)")
        elif playlist_id:
            output_dir = download_playlist(playlist_id, tonie_name)
        elif urls:
            output_dir = download_urls(urls, tonie_name)
        else:
            raise ValueError("Either playlist_id, urls or folder must be provided")

    normalize_folder(output_dir)
    upload_folder(output_dir, tonie_id)
    print(f"Finished {tonie_name}")
