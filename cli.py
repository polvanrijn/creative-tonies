"""Command line interface for creative-tonies.

Examples:
    python cli.py list
    python cli.py youtube --tonie "Bedtime" --playlist PLxxxxxxxx
    python cli.py youtube --tonie "Party" --url https://youtu.be/a --url https://youtu.be/b
    python cli.py upload --tonie "Audiobook" path/to/folder
    python cli.py normalize path/to/folder
    python cli.py sort
    python cli.py sync tonies.toml
"""
import argparse
import sys


def cmd_list(args):
    from tonies import list_tonies
    list_tonies()


def cmd_youtube(args):
    from process import download_and_upload
    if not args.playlist and not args.url:
        sys.exit("Provide --playlist or at least one --url")
    download_and_upload(playlist_id=args.playlist, urls=args.url, tonie_name=args.tonie, overwrite=args.overwrite)


def cmd_upload(args):
    from process import download_and_upload
    download_and_upload(folder=args.folder, tonie_name=args.tonie)


def cmd_normalize(args):
    from normalize import normalize_folder
    normalize_folder(args.folder, target_lufs=args.lufs, trim_silence=not args.no_trim, force=args.force)


def cmd_sort(args):
    from tonies import resolve_tonie_id, sort_all_tonies, sort_tonie
    if args.tonie:
        tonie_id = resolve_tonie_id(args.tonie)
        if not tonie_id:
            sys.exit(f"Tonie {args.tonie!r} not found")
        sort_tonie(tonie_id)
    else:
        sort_all_tonies()


def cmd_sync(args):
    """Set up several tonies at once from a TOML file (see tonies.example.toml)."""
    import tomllib
    from process import download_and_upload
    with open(args.config, "rb") as f:
        config = tomllib.load(f)
    tonies = config.get("tonie", [])
    if args.only:
        tonies = [t for t in tonies if t["name"] in args.only]
    for t in tonies:
        print(f"=== {t['name']}")
        download_and_upload(
            tonie_name=t["name"],
            playlist_id=t.get("playlist"),
            urls=t.get("urls"),
            folder=t.get("folder"),
            overwrite=args.overwrite or t.get("overwrite", False),
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fill Creative-Tonies with music from YouTube or local folders.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List your Creative-Tonies").set_defaults(func=cmd_list)

    p = sub.add_parser("youtube", help="Download from YouTube, normalise and upload")
    p.add_argument("--tonie", required=True, help="Name of the Creative-Tonie (as shown in the Tonies app)")
    p.add_argument("--playlist", help="YouTube playlist ID or URL")
    p.add_argument("--url", action="append", help="YouTube video URL (repeatable, order is kept)")
    p.add_argument("--overwrite", action="store_true", help="Download again even if albums/<tonie> exists")
    p.set_defaults(func=cmd_youtube)

    p = sub.add_parser("upload", help="Normalise and upload a local folder of audio files")
    p.add_argument("--tonie", required=True)
    p.add_argument("folder")
    p.set_defaults(func=cmd_upload)

    p = sub.add_parser("normalize", help="Only normalise the loudness of a folder (in place)")
    p.add_argument("folder")
    p.add_argument("--lufs", type=float, default=-16.0, help="Target loudness (default: -16 LUFS)")
    p.add_argument("--no-trim", action="store_true", help="Don't trim silence at start/end")
    p.add_argument("--force", action="store_true", help="Re-normalise files that were already normalised")
    p.set_defaults(func=cmd_normalize)

    p = sub.add_parser("sort", help="Sort chapters alphabetically (all tonies, or one with --tonie)")
    p.add_argument("--tonie")
    p.set_defaults(func=cmd_sort)

    p = sub.add_parser("sync", help="Set up all tonies described in a TOML file")
    p.add_argument("config", nargs="?", default="tonies.toml")
    p.add_argument("--only", action="append", help="Only process the tonie with this name (repeatable)")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_sync)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
