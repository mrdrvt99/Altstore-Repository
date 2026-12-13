import copy
import json
import os
import re
import sys
import urllib.error
import urllib.request

REPOSITORY = "mrdrvt99/ytmace"
SOURCE_FILE = "ytmusic.json"
APP_NAME = "YTMACE"
BUNDLE_IDENTIFIER = "com.google.ios.youtubemusic"
ICON_URL = "https://raw.githubusercontent.com/mrdrvt99/Altstore-Repository/main/assets/YTMusic.png"
FORCE = os.environ.get("FORCE", "false").lower() == "true"
TOKEN = os.environ.get("GH_TOKEN", "")


def fetch_json(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "altstore-repository-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API returned HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"GitHub API request failed: {error}") from error


def release_version(release, asset_name):
    match = re.fullmatch(
        r"YTMACE_(\d+(?:\.\d+)+)_YouTubeMusic_(\d+(?:\.\d+)+)\.ipa",
        asset_name,
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(1), match.group(2)

    tag_version = release.get("tag_name", "").removeprefix("v")
    version_match = re.search(r"\d+(?:\.\d+)+", tag_version)
    if not version_match:
        raise RuntimeError(f"Cannot determine YTMACE version from {asset_name} or release tag")
    return version_match.group(0), "Unknown"


def main():
    releases = fetch_json(
        f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=100"
    )
    release_asset = None
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        asset = next(
            (
                item
                for item in release.get("assets", [])
                if item.get("name", "").lower().endswith(".ipa")
            ),
            None,
        )
        if asset:
            release_asset = (release, asset)
            break

    if release_asset is None:
        print("No published YTMACE release with an IPA asset was found.")
        return 0

    release, asset = release_asset
    tweak_version, music_version = release_version(release, asset["name"])
    published_at = release.get("published_at")
    if not published_at:
        raise RuntimeError(f"Release {release.get('tag_name')} has no published_at timestamp")
    release_notes = (release.get("body") or "").strip()
    if not release_notes:
        raise RuntimeError(f"Release {release.get('tag_name')} has no release notes")

    date = published_at[:19] + "Z"
    version_description = f"YTMACE {tweak_version} | YouTube Music {music_version}"
    localized_description = (
        f"{version_description} | {asset['name'].removesuffix('.ipa')}\n\n{release_notes}"
    )
    version = {
        "version": tweak_version,
        "date": date,
        "localizedDescription": localized_description,
        "downloadURL": asset["browser_download_url"],
        "size": asset["size"],
        "minOSVersion": "17.0",
    }

    with open(SOURCE_FILE, "r", encoding="utf-8") as handle:
        source = json.load(handle)

    apps = source.get("apps")
    if not isinstance(apps, list):
        raise RuntimeError(f"{SOURCE_FILE} does not contain an apps array")

    source["subtitle"] = "Automated YTMusicUltimate and YTMACE IPA builds"
    source["description"] = (
        "AltStore/SideStore/Feather source for YTMusicUltimate and YTMACE."
    )

    app = next((item for item in apps if item.get("name") == APP_NAME), None)
    original_app = next(
        (item for item in apps if item.get("name") == "YTMusicUltimate"),
        None,
    )

    created = app is None
    if created:
        app = {
            "name": APP_NAME,
            "bundleIdentifier": BUNDLE_IDENTIFIER,
            "developerName": "mrdrvt99",
            "subtitle": APP_NAME,
            "category": "music",
            "version": tweak_version,
            "versionDate": date,
            "versionDescription": version_description,
            "downloadURL": asset["browser_download_url"],
            "size": asset["size"],
            "localizedDescription": localized_description,
            "iconURL": ICON_URL,
            "tintColor": "FF0000",
            "screenshotURLs": [],
            "versions": [],
        }
        if original_app and "appPermissions" in original_app:
            app["appPermissions"] = copy.deepcopy(original_app["appPermissions"])
        apps.append(app)

    previous_versions = app.get("versions", [])
    versions_by_url = {
        item.get("downloadURL"): item
        for item in previous_versions
        if isinstance(item, dict) and item.get("downloadURL")
    }
    versions_by_url[version["downloadURL"]] = version
    versions = list(versions_by_url.values())
    versions.sort(key=lambda item: item.get("date", ""), reverse=True)

    current = not created and app.get("downloadURL") == version["downloadURL"]

    app.update(
        {
            "bundleIdentifier": BUNDLE_IDENTIFIER,
            "developerName": "mrdrvt99",
            "subtitle": APP_NAME,
            "category": "music",
            "version": tweak_version,
            "versionDate": date,
            "versionDescription": version_description,
            "downloadURL": asset["browser_download_url"],
            "size": asset["size"],
            "localizedDescription": localized_description,
            "iconURL": ICON_URL,
            "tintColor": "FF0000",
            "screenshotURLs": app.get("screenshotURLs", []),
            "versions": versions,
        }
    )

    ordered_apps = []
    for preferred_name in ("YTMusicUltimate", APP_NAME):
        preferred = next((item for item in apps if item.get("name") == preferred_name), None)
        if preferred is not None:
            ordered_apps.append(preferred)
    ordered_apps.extend(
        item for item in apps
        if item.get("name") not in ("YTMusicUltimate", APP_NAME)
    )
    source["apps"] = ordered_apps

    with open(SOURCE_FILE, "w", encoding="utf-8") as handle:
        json.dump(source, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    if current and not FORCE:
        print(f"{SOURCE_FILE}: {APP_NAME} is already up to date ({tweak_version}); source ordering checked.")
        return 0

    print(
        f"Updated {SOURCE_FILE}: {APP_NAME} {tweak_version} "
        f"(YouTube Music {music_version}, {release.get('tag_name')})"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"::error::{error}", file=sys.stderr)
        raise SystemExit(1)
