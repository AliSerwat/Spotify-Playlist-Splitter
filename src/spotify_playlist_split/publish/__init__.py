import requests

from spotify_playlist_split.config import Settings
from spotify_playlist_split.log import log
from spotify_playlist_split.publish.api import PremiumRequiredError, publish_via_api
from spotify_playlist_split.publish.paste import (
    load_part_files,
    print_api_publish_summary,
    print_make_public_checklist,
    publish_via_paste,
)


def publish(settings: Settings) -> list[dict]:
    log("PUBLISH START")

    parts = load_part_files(settings.output_dir, settings.source_prefix)
    published: list[dict] = []

    mode = settings.publish_mode
    if mode == "paste":
        published = publish_via_paste(parts)
    elif mode == "api":
        published = publish_via_api(parts, settings)
    elif mode == "auto":
        try:
            published = publish_via_api(parts, settings)
        except (
            PremiumRequiredError,
            requests.ConnectionError,
            requests.Timeout,
        ) as exc:
            log(f"API publish unavailable: {exc}")
            log("Falling back to paste assistant...")
            published = publish_via_paste(parts)
    else:
        raise ValueError(f"Unknown publish_mode: {mode!r}")

    log("PUBLISH DONE")

    if published and published[0].get("method") == "api":
        print_api_publish_summary(published, make_public=settings.make_public)
    elif settings.make_public:
        print_make_public_checklist(published)
    else:
        print("\nPlaylists created (private):")
        for entry in published:
            print(f"  - {entry['name']} ({entry['tracks']} tracks)")

    return published
