"""Checks the FiveM artifact server for new builds and returns download URLs."""
from __future__ import annotations
import re
import threading
from typing import Optional, Callable
import requests

_LISTING_URL = (
    "https://runtime.fivem.net/artifacts/fivem/build_server_windows/master/"
)
# All download URLs must include /master/ between build_server_windows and the build folder
_BASE_URL = "https://runtime.fivem.net/artifacts/fivem/build_server_windows/master/"


class UpdateInfo:
    def __init__(self, build: int, url: str, channel: str, is_new: bool):
        self.build   = build
        self.url     = url
        self.channel = channel
        self.is_new  = is_new

    def __repr__(self):
        return f"<UpdateInfo build={self.build} channel={self.channel} is_new={self.is_new}>"


class UpdateCheckError(Exception):
    pass


def _parse_listing(html: str, channel: str) -> tuple[int, str]:
    """
    Parse the artifact listing HTML and return (build_number, download_url)
    for the requested channel.

    The page reliably contains lines like:
      LATEST RECOMMENDED (25770)
      href=".../25770-<hash>/server.7z"

      LATEST OPTIONAL (7290)
      href=".../7290-<hash>/server.7z"

    And a table of all builds:
      href=".../26389-<hash>/server.7z"
    """

    # ── Strategy 1: extract labelled recommended/optional links ──────────
    if channel in ("release", "optional"):
        label = "RECOMMENDED" if channel == "release" else "OPTIONAL"
        m = re.search(
            r'LATEST\s+' + label + r'\s*\((\d+)\)',
            html, re.IGNORECASE
        )
        if m:
            build = int(m.group(1))
            # Find any href containing this build number followed by a hash
            href_m = re.search(
                r'href="([^"]*?/' + str(build) + r'-([0-9a-f]{20,})/server\.7z)"',
                html, re.IGNORECASE
            )
            if href_m:
                raw = href_m.group(1)
                build_hash = href_m.group(2)
                # Always construct a clean absolute URL with /master/
                url = f"{_BASE_URL}{build}-{build_hash}/server.7z"
                return build, url

    # ── Strategy 2: highest build number in full listing ─────────────────
    # Hrefs may be relative (../build_server_windows/master/NNNNN-hash/server.7z)
    # or absolute. Extract just build number + hash and reconstruct correctly.
    matches = re.findall(
        r'href="[^"]*?/(\d{4,6})-([0-9a-f]{20,})/server\.7z"',
        html, re.IGNORECASE
    )
    if not matches:
        raise UpdateCheckError(
            "Could not find any build links in the artifact page. "
            "The page format may have changed."
        )

    builds = [(int(b), h) for b, h in matches]
    best_build, best_hash = max(builds, key=lambda x: x[0])
    # Construct clean URL: always .../build_server_windows/master/<build>-<hash>/server.7z
    url = f"{_BASE_URL}{best_build}-{best_hash}/server.7z"
    return best_build, url


class UpdateChecker:
    def __init__(self, cfg: dict,
                 on_update: Optional[Callable[["UpdateInfo"], None]] = None):
        self.cfg        = cfg
        self.on_update  = on_update
        self._stop      = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.latest_info: Optional[UpdateInfo] = None
        self.last_error: str = ""

    # ── Public ──────────────────────────────────────────────────────────

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="UpdateChecker"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def check_now(self) -> tuple[Optional[UpdateInfo], str]:
        """Synchronous check — safe to call from any thread."""
        try:
            info = self._do_check()
            self.last_error = ""
            return info, ""
        except UpdateCheckError as exc:
            self.last_error = str(exc)
            return None, str(exc)
        except Exception as exc:
            msg = f"Unexpected error: {exc}"
            self.last_error = msg
            return None, msg

    # ── Internal ────────────────────────────────────────────────────────

    def _loop(self) -> None:
        interval = max(60, self.cfg["updates"].get("check_interval_hours", 6) * 3600)
        self._stop.wait(15)
        while not self._stop.is_set():
            try:
                info = self._do_check()
                self.last_error = ""
                if info and info.is_new and self.on_update:
                    try:
                        self.on_update(info)
                    except Exception:
                        pass
            except Exception as exc:
                self.last_error = str(exc)
            self._stop.wait(interval)

    def _do_check(self) -> UpdateInfo:
        channel    = self.cfg["updates"].get("channel", "release")
        last_known = int(self.cfg["updates"].get("last_known_build", 0))

        # Fetch the listing page
        try:
            resp = requests.get(
                _LISTING_URL,
                timeout=15,
                headers={"User-Agent": "FiveMServerManager/1.0"},
            )
        except requests.exceptions.ConnectionError:
            raise UpdateCheckError(
                "Cannot reach runtime.fivem.net — check your internet connection."
            )
        except requests.exceptions.Timeout:
            raise UpdateCheckError("Request timed out after 15 seconds.")
        except requests.exceptions.RequestException as exc:
            raise UpdateCheckError(f"Network error: {exc}")

        if resp.status_code != 200:
            raise UpdateCheckError(
                f"Artifact server returned HTTP {resp.status_code}."
            )

        build, url = _parse_listing(resp.text, channel)
        is_new = build > last_known

        info = UpdateInfo(build=build, url=url, channel=channel, is_new=is_new)
        self.latest_info = info
        return info
