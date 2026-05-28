# Exportify CSV columns

Export your playlist from [Exportify](https://exportify.app/) and save the CSV under `data/`.

## Required

At least one column must contain Spotify track URIs (`spotify:track:...`). Exportify usually names this column **Track URI**.

## Recognized column names

The splitter checks these names first:

- `Track URI` (Exportify default)
- `Spotify URI`
- `URI`
- `uri`
- `track_uri`

If none match, any column whose sample values contain `spotify:track:` is used automatically.

## Example row

| Track Name | Artist Name(s) | Track URI |
|------------|----------------|-----------|
| Example Song | Example Artist | spotify:track:6rqhFgbbKwnb9MLmUQDhG6 |

Rows without a valid `spotify:track:` URI are skipped with a log message.
