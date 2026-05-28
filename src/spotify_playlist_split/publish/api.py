import base64
import hashlib
import secrets
import threading
import time
import urllib.parse
import webbrowser

import requests
from flask import Flask, request

from spotify_playlist_split.config import ACCOUNTS_BASE, API_BASE, SCOPES, Settings
from spotify_playlist_split.log import log

app = Flask(__name__)
auth_event = threading.Event()
code_holder: dict = {}
server_started = False
access_token: str | None = None
refresh_token: str | None = None

RETRYABLE_ERRORS = (requests.ConnectionError, requests.Timeout)


class PremiumRequiredError(RuntimeError):
    pass


def spotify_session() -> requests.Session:
    """Ignore Throne/Windows HTTP_PROXY env vars; connect directly to Spotify."""
    s = requests.Session()
    s.trust_env = False
    return s


SESSION = spotify_session()


def request_with_retry(method: str, url: str, **kwargs) -> requests.Response:
    kwargs.setdefault("timeout", 30)
    last_exc = None
    for attempt in range(3):
        try:
            return SESSION.request(method, url, **kwargs)
        except RETRYABLE_ERRORS as exc:
            last_exc = exc
            if attempt < 2:
                wait = 2**attempt
                log(f"Network error ({exc.__class__.__name__}), retry in {wait}s...")
                time.sleep(wait)
    raise last_exc


def generate_code_verifier() -> str:
    return secrets.token_urlsafe(96)[:128]


def generate_code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")


@app.route("/callback")
def callback():
    code = request.args.get("code")
    error = request.args.get("error")

    if error:
        log(f"OAuth error: {error}")
        auth_event.set()
        return "Auth failed"

    code_holder["code"] = code
    log("OAuth callback received code")
    auth_event.set()
    return "Authentication successful. You can close this tab."


def run_server():
    log("Starting Flask server on 127.0.0.1:8888 ...")
    app.run(port=8888, debug=False, use_reloader=False)


def start_login(settings: Settings) -> tuple[str, str]:
    global server_started

    if not settings.client_id:
        raise RuntimeError("Set SPOTIFY_CLIENT_ID (e.g. in .env) for API publish mode.")

    code_holder.clear()
    auth_event.clear()

    verifier = generate_code_verifier()
    challenge = generate_code_challenge(verifier)
    state = secrets.token_urlsafe(16)

    auth_url = f"{ACCOUNTS_BASE}/authorize?" + urllib.parse.urlencode(
        {
            "client_id": settings.client_id,
            "response_type": "code",
            "redirect_uri": settings.redirect_uri,
            "scope": SCOPES,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
    )

    if not server_started:
        threading.Thread(target=run_server, daemon=True).start()
        server_started = True
        time.sleep(0.5)

    log("Opening browser for authentication...")
    webbrowser.open(auth_url)

    start_time = time.time()
    last_log = start_time
    while True:
        if "code" in code_holder:
            break
        if time.time() - start_time > 300:
            raise TimeoutError("OAuth timeout: no callback received")
        if time.time() - last_log >= 5:
            log("...still waiting for Spotify callback")
            last_log = time.time()
        time.sleep(0.5)

    code = code_holder.get("code")
    if not code:
        raise RuntimeError("OAuth failed: code missing after callback")
    return code, verifier


def get_tokens(code: str, verifier: str, settings: Settings) -> None:
    global access_token, refresh_token

    r = request_with_retry(
        "POST",
        f"{ACCOUNTS_BASE}/api/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_id": settings.client_id,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.redirect_uri,
            "code_verifier": verifier,
        },
    )
    if r.status_code != 200:
        log(f"Token error response: {r.text}")
        r.raise_for_status()

    data = r.json()
    access_token = data["access_token"]
    refresh_token = data.get("refresh_token")
    log("Tokens received")


def refresh_access_token(settings: Settings) -> None:
    global access_token

    if not refresh_token:
        raise RuntimeError("No refresh token available; re-run login")
    if not settings.client_secret:
        raise RuntimeError("Set SPOTIFY_CLIENT_SECRET env var for token refresh.")

    auth_header = base64.b64encode(
        f"{settings.client_id}:{settings.client_secret}".encode()
    ).decode()

    r = request_with_retry(
        "POST",
        f"{ACCOUNTS_BASE}/api/token",
        headers={
            "Authorization": f"Basic {auth_header}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
    )
    if r.status_code != 200:
        log(f"Refresh error response: {r.text}")
        r.raise_for_status()

    access_token = r.json()["access_token"]
    log("Token refreshed")


def api_headers() -> dict:
    return {"Authorization": f"Bearer {access_token}"}


def safe_get(url: str, params=None, *, settings: Settings):
    while True:
        r = request_with_retry("GET", url, headers=api_headers(), params=params)
        if r.status_code == 401:
            refresh_access_token(settings)
            continue
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", 1)))
            continue
        if not r.ok:
            log(f"GET error {r.status_code}: {r.text}")
            r.raise_for_status()
        return r.json()


def safe_post(url: str, json_body=None, *, settings: Settings):
    while True:
        r = request_with_retry("POST", url, headers=api_headers(), json=json_body)
        if r.status_code == 401:
            refresh_access_token(settings)
            continue
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", 1)))
            continue
        if not r.ok:
            log(f"POST error {r.status_code}: {r.text}")
            r.raise_for_status()
        return r.json() if r.text else {}


def check_api_access() -> bool:
    r = request_with_retry("GET", f"{API_BASE}/me", headers=api_headers())
    if r.status_code == 403 and "premium subscription required" in r.text.lower():
        raise PremiumRequiredError(
            "Spotify blocked API access: Premium required for the developer app owner.\n"
            "Subscribe to Spotify Premium on the account that owns your Developer app,\n"
            "or set publish_mode='paste' to use the desktop paste assistant."
        )
    if not r.ok:
        log(f"API access check failed {r.status_code}: {r.text}")
        r.raise_for_status()
    log(f"API access OK (logged in as {r.json().get('display_name', 'user')})")
    return True


def create_playlist_api(
    name: str, description: str, *, settings: Settings
) -> tuple[str, str]:
    data = safe_post(
        f"{API_BASE}/me/playlists",
        json_body={
            "name": name,
            "public": settings.make_public,
            "description": description,
        },
        settings=settings,
    )
    return data["id"], data.get("external_urls", {}).get("spotify", "")


def add_items_api(playlist_id: str, uris: list[str], *, settings: Settings) -> None:
    safe_post(
        f"{API_BASE}/playlists/{playlist_id}/items",
        json_body={"uris": uris},
        settings=settings,
    )


def publish_via_api(parts: list[dict], settings: Settings) -> list[dict]:
    log("Publishing via Spotify API...")
    code, verifier = start_login(settings)
    get_tokens(code, verifier, settings)
    check_api_access()

    source_prefix = settings.source_prefix
    published = []
    total = len(parts)
    for part in parts:
        log(f"Creating {part['name']} ({part['count']} tracks)...")
        pid, url = create_playlist_api(
            part["name"],
            f"Part {part['part']} of {total} from {source_prefix}",
            settings=settings,
        )
        add_items_api(pid, part["uris"], settings=settings)
        published.append(
            {
                "name": part["name"],
                "tracks": part["count"],
                "url": url,
                "method": "api",
            }
        )
        log(f"Created {part['name']}")

    return published
