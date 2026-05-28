import os
from dataclasses import dataclass
from pathlib import Path

URI_COLUMN_CANDIDATES = [
    "Track URI",
    "Spotify URI",
    "URI",
    "uri",
    "track_uri",
]

SCOPES = (
    "playlist-read-private "
    "playlist-read-collaborative "
    "playlist-modify-public "
    "playlist-modify-private "
    "user-read-private"
)

API_BASE = "https://api.spotify.com/v1"
ACCOUNTS_BASE = "https://accounts.spotify.com"


@dataclass
class Settings:
    input_csv: str = "data/playlist.csv"
    output_dir: str = "output/playlist_parts"
    chunk_size: int = 100
    name_prefix: str | None = None
    publish_mode: str = "paste"
    make_public: bool = True
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = "http://127.0.0.1:8888/callback"

    @classmethod
    def from_env(cls) -> "Settings":
        def _bool(name: str, default: bool) -> bool:
            raw = os.environ.get(name)
            if raw is None:
                return default
            return raw.strip().lower() in ("1", "true", "yes", "on")

        name_prefix = os.environ.get("PART_NAME_PREFIX")
        if name_prefix == "":
            name_prefix = None

        chunk_raw = os.environ.get("CHUNK_SIZE", "100")
        return cls(
            input_csv=os.environ.get("INPUT_CSV", "data/playlist.csv"),
            output_dir=os.environ.get("OUTPUT_DIR", "output/playlist_parts"),
            chunk_size=int(chunk_raw),
            name_prefix=name_prefix,
            publish_mode=os.environ.get("PUBLISH_MODE", "paste"),
            make_public=_bool("MAKE_PUBLIC", True),
            client_id=os.environ.get("SPOTIFY_CLIENT_ID", ""),
            client_secret=os.environ.get("SPOTIFY_CLIENT_SECRET", ""),
            redirect_uri=os.environ.get(
                "SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"
            ),
        )

    @property
    def source_prefix(self) -> str:
        if self.name_prefix:
            return self.name_prefix
        return Path(self.input_csv).stem.replace("_", " ").title()
