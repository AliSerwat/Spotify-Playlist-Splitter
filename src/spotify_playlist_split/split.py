import re
from pathlib import Path

import pandas as pd

from spotify_playlist_split.config import URI_COLUMN_CANDIDATES
from spotify_playlist_split.log import log


def find_uri_column(df: pd.DataFrame) -> str:
    for col in URI_COLUMN_CANDIDATES:
        if col in df.columns:
            return col

    for col in df.columns:
        sample = df[col].dropna().astype(str).head(20)
        if sample.str.contains(r"spotify:track:", regex=True, na=False).any():
            return col

    raise ValueError(
        "Could not find a track URI column. Expected Exportify columns like "
        "'Track URI' or a column containing spotify:track:... values."
    )


def normalize_uri(value) -> str | None:
    if pd.isna(value):
        return None

    text = str(value).strip()
    if not text:
        return None

    if text.startswith("spotify:track:"):
        return text

    match = re.search(r"spotify:track:[A-Za-z0-9]+", text)
    if match:
        return match.group(0)

    return None


def load_tracks(input_csv: str) -> tuple[pd.DataFrame, str]:
    path = Path(input_csv)
    if not path.exists():
        raise FileNotFoundError(
            f"Input CSV not found: {path.resolve()}\n"
            "Export your playlist from https://exportify.app/ first."
        )

    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"Input CSV is empty: {path}")

    uri_col = find_uri_column(df)
    df = df.copy()
    df["_uri"] = df[uri_col].map(normalize_uri)

    valid = df[df["_uri"].notna()].copy()
    dropped = len(df) - len(valid)
    if dropped:
        log(f"Skipped {dropped} row(s) without a valid spotify:track URI")

    if valid.empty:
        raise ValueError("No valid track URIs found in the CSV.")

    log(f"Loaded {len(valid)} tracks from column '{uri_col}'")
    return valid, uri_col


def chunk_rows(df: pd.DataFrame, n: int) -> list[pd.DataFrame]:
    return [df.iloc[i : i + n].copy() for i in range(0, len(df), n)]


def split_playlist_csv(
    input_csv: str,
    output_dir: str,
    chunk_size: int,
    name_prefix: str | None = None,
) -> dict:
    tracks_df, uri_col = load_tracks(input_csv)

    if name_prefix is None:
        name_prefix = Path(input_csv).stem.replace("_", " ").title()

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    parts = chunk_rows(tracks_df, chunk_size)
    created = []

    for i, part_df in enumerate(parts, 1):
        part_label = f"part_{i:02d}"
        csv_file = out_path / f"{part_label}.csv"
        uri_file = out_path / f"{part_label}_uris.txt"

        export_df = part_df.drop(columns=["_uri"])
        export_df.to_csv(csv_file, index=False)

        uris = part_df["_uri"].tolist()
        uri_file.write_text("\n".join(uris) + "\n", encoding="utf-8")

        created.append(
            {
                "part": i,
                "name": f"{name_prefix} Part {i:02d}",
                "tracks": len(part_df),
                "csv": str(csv_file.resolve()),
                "uris": str(uri_file.resolve()),
            }
        )
        log(f"Wrote {part_label}: {len(part_df)} tracks")

    return {
        "total_tracks": len(tracks_df),
        "uri_column": uri_col,
        "name_prefix": name_prefix,
        "parts": created,
    }
