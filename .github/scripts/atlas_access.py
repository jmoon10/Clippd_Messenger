"""Manage a single temporary Atlas IP access entry for this GitHub Actions run."""

import os
import sys
import time
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address

import requests


def main(action):
    project = os.environ["ATLAS_PROJECT_ID"]
    url = f"https://cloud.mongodb.com/api/atlas/v2/groups/{project}/accessList"
    label = f"Clippd run {os.environ['GITHUB_RUN_ID']} attempt {os.environ['GITHUB_RUN_ATTEMPT']}"

    if action == "grant":
        result = requests.get("https://api.ipify.org", timeout=10)
        result.raise_for_status()
        ip = IPv4Address(result.text.strip())
    else:
        ip = IPv4Address(os.environ["RUNNER_IP"])
    if not ip.is_global:
        raise ValueError("Expected a public IPv4 address")

    token = requests.post(
        "https://cloud.mongodb.com/api/oauth/token",
        auth=(os.environ["ATLAS_CLIENT_ID"], os.environ["ATLAS_CLIENT_SECRET"]),
        data={"grant_type": "client_credentials"},
        timeout=15,
    )
    token.raise_for_status()
    headers = {
        "Authorization": "Bearer " + token.json()["access_token"],
        "Accept": "application/vnd.atlas.2023-01-01+json",
    }

    def atlas(method, path="", **kwargs):
        response = requests.request(method, url + path, headers=headers, timeout=15, **kwargs)
        if method == "GET" and response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json() if response.content else None

    path = f"/{ip}"
    entry = atlas("GET", path)
    if action == "revoke":
        if entry and entry.get("comment") == label and entry.get("deleteAfterDate"):
            atlas("DELETE", path)
            print("Removed this run's temporary Atlas entry.")
        return

    if entry is None:
        # Atlas expires the entry even if GitHub shuts down before cleanup.
        expires = datetime.now(UTC) + timedelta(minutes=30)
        atlas("POST", json=[{
            "ipAddress": str(ip),
            "comment": label,
            "deleteAfterDate": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }])
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print(f"ip={ip}", file=output)
    else:
        print("Preserving the existing Atlas entry.")

    for _ in range(24):
        status = atlas("GET", path + "/status") or {}
        state = status.get("STATUS") or status.get("status")
        if state == "ACTIVE":
            print("Atlas network access is active.")
            return
        if state == "FAILED":
            raise RuntimeError("Atlas failed to activate the network entry")
        time.sleep(5)
    raise TimeoutError("Timed out waiting for Atlas network access")


if __name__ == "__main__":
    if sys.argv[1:] not in (["grant"], ["revoke"]):
        raise SystemExit("Expected grant or revoke")
    main(sys.argv[1])
