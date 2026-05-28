import re
from pathlib import Path

import pyperclip

from spotify_playlist_split.log import log


def load_part_files(parts_dir: str, name_prefix: str) -> list[dict]:
    parts_path = Path(parts_dir)
    if not parts_path.exists():
        raise FileNotFoundError(
            f"Parts directory not found: {parts_path.resolve()}\n"
            "Run the split step first."
        )

    uri_files = sorted(parts_path.glob("part_*_uris.txt"))
    if not uri_files:
        raise FileNotFoundError(
            f"No part_*_uris.txt files found in {parts_path.resolve()}"
        )

    parts = []
    for uri_file in uri_files:
        match = re.search(r"part_(\d+)_uris\.txt$", uri_file.name)
        part_num = int(match.group(1)) if match else len(parts) + 1

        uris = [
            line.strip()
            for line in uri_file.read_text(encoding="utf-8").splitlines()
            if line.strip().startswith("spotify:track:")
        ]
        if not uris:
            raise ValueError(f"No valid track URIs in {uri_file}")

        parts.append(
            {
                "part": part_num,
                "name": f"{name_prefix} Part {part_num:02d}",
                "uris": uris,
                "count": len(uris),
                "uri_file": str(uri_file.resolve()),
            }
        )

    log(f"Loaded {len(parts)} part file(s) from {parts_path.resolve()}")
    return parts


def print_make_public_checklist(published: list[dict]) -> None:
    print("\nMake each playlist public (Spotify desktop):")
    print("  1. Right-click the playlist -> Make Public")
    print("     (or open playlist -> ... menu -> Make Public)")
    print("\nPlaylists to publish:")
    for entry in published:
        print(
            f"  - {entry['name']} "
            f"({entry.get('tracks', entry.get('count', '?'))} tracks)"
        )


def print_api_publish_summary(published: list[dict], *, make_public: bool) -> None:
    print("\nPublished playlists:")
    for entry in published:
        public_note = "public" if make_public else "private"
        print(
            f"  - {entry['name']} ({entry['tracks']} tracks, {public_note})"
            f" -> {entry.get('url', 'URL unavailable')}"
        )


def publish_via_paste(parts: list[dict]) -> list[dict]:
    log("Publishing via desktop paste assistant...")
    print("\nOpen the Spotify DESKTOP app before continuing.")
    print("Paste does not work reliably in the web or mobile apps.")
    print("Throne TUN + System proxy can stay enabled for this mode.\n")

    published = []
    for i, part in enumerate(parts, 1):
        uri_text = "\n".join(part["uris"])
        pyperclip.copy(uri_text)

        print("=" * 60)
        print(f"Part {i}/{len(parts)}: {part['name']} ({part['count']} tracks)")
        print(f"Source file: {part['uri_file']}")
        print("\nTrack URIs copied to clipboard.")
        print("Steps:")
        print(f"  1. Create a new empty playlist named: {part['name']}")
        print("  2. Click inside the playlist track list")
        print("  3. Paste with Ctrl+V")
        input("  4. Press Enter here when done...")

        published.append(
            {
                "name": part["name"],
                "tracks": part["count"],
                "method": "paste",
            }
        )
        log(f"Pasted {part['name']}")

    return published
