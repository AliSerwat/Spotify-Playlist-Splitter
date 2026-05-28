import argparse
import sys
from pathlib import Path

from spotify_playlist_split import __version__
from spotify_playlist_split.config import Settings
from spotify_playlist_split.log import log
from spotify_playlist_split.publish import publish
from spotify_playlist_split.split import split_playlist_csv


def _cmd_split(args: argparse.Namespace, settings: Settings) -> int:
    input_csv = args.input or settings.input_csv
    output_dir = args.output or settings.output_dir
    chunk_size = args.chunk_size or settings.chunk_size
    name_prefix = (
        args.name_prefix if args.name_prefix is not None else settings.name_prefix
    )

    log("SPLIT START")
    result = split_playlist_csv(
        input_csv=input_csv,
        output_dir=output_dir,
        chunk_size=chunk_size,
        name_prefix=name_prefix,
    )
    log("SPLIT DONE")

    print("\nSummary:")
    print(f"  Total tracks: {result['total_tracks']}")
    print(f"  URI column:   {result['uri_column']}")
    print(f"  Parts:        {len(result['parts'])} (max {chunk_size} tracks each)")
    print(f"  Output dir:   {Path(output_dir).resolve()}")

    print("\nFiles created:")
    for entry in result["parts"]:
        print(f"  - {entry['name']} ({entry['tracks']} tracks)")
        print(f"      CSV:  {entry['csv']}")
        print(f"      URIs: {entry['uris']}")

    return 0


def _cmd_publish(args: argparse.Namespace, settings: Settings) -> int:
    if args.output:
        settings.output_dir = args.output
    if args.mode:
        settings.publish_mode = args.mode
    if args.name_prefix is not None:
        settings.name_prefix = args.name_prefix
    if args.input:
        settings.input_csv = args.input

    publish(settings)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="spotify-split",
        description="Split Exportify CSV playlists and publish to Spotify.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    split_parser = subparsers.add_parser(
        "split", help="Split a playlist CSV into parts"
    )
    split_parser.add_argument("--input", "-i", help="Input CSV path")
    split_parser.add_argument("--output", "-o", help="Output directory for parts")
    split_parser.add_argument(
        "--chunk-size", type=int, default=None, help="Tracks per part (default: 100)"
    )
    split_parser.add_argument(
        "--name-prefix", default=None, help="Playlist name prefix"
    )

    publish_parser = subparsers.add_parser(
        "publish", help="Publish split parts to Spotify"
    )
    publish_parser.add_argument(
        "--output", "-o", help="Directory containing part_*_uris.txt files"
    )
    publish_parser.add_argument(
        "--mode",
        choices=("paste", "api", "auto"),
        help="Publish mode (default: paste)",
    )
    publish_parser.add_argument(
        "--input",
        "-i",
        help="Original CSV (used for default playlist name prefix)",
    )
    publish_parser.add_argument(
        "--name-prefix", default=None, help="Playlist name prefix"
    )

    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "split":
        return _cmd_split(args, settings)
    if args.command == "publish":
        return _cmd_publish(args, settings)

    parser.error(f"Unknown command: {args.command}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
