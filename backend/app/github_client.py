"""Read-only GitHub.com requests and bounded artifact downloads."""
import json
import logging
import os
import re
import time
from contextlib import contextmanager

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

API = "https://api.github.com"
MAX_ARCHIVE = 16 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024
SLUG = re.compile(r"[A-Za-z0-9_.-]+")


def cipher():
    try:
        return Fernet(os.environ.get("FLAKEGUARD_FERNET_KEY", "").encode())
    except (ValueError, TypeError) as error:
        raise HTTPException(503, "Configure a persistent FLAKEGUARD_FERNET_KEY on the backend.") from error


def decrypt(ciphertext):
    try:
        return cipher().decrypt(ciphertext).decode()
    except InvalidToken as error:
        raise HTTPException(503, "Restore the integration encryption key or disconnect and reconnect.") from error


@contextmanager
def github_client():
    # Signed storage URLs are temporary credentials. Omit HTTP wire logging.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    with httpx.Client(timeout=httpx.Timeout(15, connect=5), trust_env=False, follow_redirects=False) as client:
        yield client


def safe_storage_url(location):
    url = httpx.URL(location)
    if (url.scheme != "https" or url.userinfo or url.port not in (None, 443)
            or not url.host.endswith((".blob.core.windows.net", ".githubusercontent.com"))):
        raise HTTPException(502, "Unsupported GitHub artifact storage redirect.")
    return url


def fetch(client, path, token, *, params=None, archive=False):
    url = API + path
    headers = {"Accept": "application/vnd.github+json", "Accept-Encoding": "identity",
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    limit = MAX_ARCHIVE if archive else MAX_JSON
    deadline = time.monotonic() + 60
    try:
        for _ in range(4):
            with client.stream("GET", url, headers=headers, params=params) as response:
                if time.monotonic() > deadline:
                    raise HTTPException(504, "GitHub request timed out.")
                code = response.status_code
                if archive and code in (301, 302, 303, 307, 308):
                    url = safe_storage_url(response.headers.get("location", ""))
                    headers = {"Accept-Encoding": "identity"}
                    params = None
                    continue
                if code != 200:
                    rate = (code == 429 or code == 403 and (
                        response.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in response.headers))
                    retry = response.headers.get("retry-after", "")
                    if rate:
                        raise HTTPException(429, "GitHub rate limit reached. Retry later.",
                                            headers={"Retry-After": retry} if retry.isdigit() else None)
                    messages = {401: "GitHub credential rejected.", 403: "GitHub denied access or limited requests.",
                                404: "GitHub resource unavailable.", 410: "GitHub artifact expired.",
                                422: "GitHub rejected the query."}
                    raise HTTPException(code if code in messages else 502, messages.get(code, "GitHub request failed."))
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise HTTPException(502, "Unexpected HTTP content encoding.")
                data = bytearray()
                for block in response.iter_bytes():
                    if time.monotonic() > deadline:
                        raise HTTPException(504, "GitHub download timed out.")
                    if len(data) + len(block) > limit:
                        raise HTTPException(413, "GitHub response exceeds the size limit.")
                    data.extend(block)
                if archive:
                    return bytes(data)
                payload = json.loads(data)
                if path == "/user/repos":
                    rows = payload
                elif isinstance(payload, dict):
                    collection = ("workflow_runs" if path.endswith("/actions/runs") else
                                  "artifacts" if path.endswith("/artifacts") else
                                  "items" if path == "/search/repositories" else None)
                    rows = payload.get(collection) if collection else []
                else:
                    raise HTTPException(502, "Invalid GitHub response structure.")
                if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                    raise HTTPException(502, "Invalid GitHub collection.")
                return payload, "next" in response.links
    except httpx.TimeoutException as error:
        raise HTTPException(504, "GitHub request timed out.") from error
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError) as error:
        raise HTTPException(502, "Invalid or unavailable GitHub response.") from error
    raise HTTPException(502, "Too many artifact storage redirects.")


def repository_view(raw):
    owner = raw.get("owner")
    owner = owner.get("login") if isinstance(owner, dict) else None
    name = raw.get("name")
    if (type(raw.get("id")) is not int or raw["id"] <= 0
            or any(not isinstance(part, str) or not SLUG.fullmatch(part) or part in (".", "..") for part in (owner, name))):
        raise HTTPException(502, "Invalid repository metadata.")
    return {"id": raw["id"], "owner": owner, "name": name, "default_branch": raw.get("default_branch"),
            "visibility": raw.get("visibility"), "url": raw.get("html_url")}


def run_view(raw, repo_id):
    if type(raw.get("id")) is not int or raw["id"] <= 0 or not isinstance(raw.get("repository"), dict):
        raise HTTPException(502, "Invalid workflow run metadata.")
    if raw["repository"].get("id") != repo_id:
        raise HTTPException(409, "Workflow run repository mismatch.")
    fields = ("id", "workflow_id", "name", "run_number", "run_attempt", "head_branch", "head_sha",
              "status", "conclusion", "created_at", "updated_at", "completed_at", "run_started_at")
    return {key: raw.get(key) for key in fields}


def artifact_view(raw, repo_id, run_id):
    owner = raw.get("workflow_run") or {}
    size = raw.get("size_in_bytes")
    if (not isinstance(owner, dict) or type(raw.get("id")) is not int or raw["id"] <= 0
            or type(raw.get("expired")) is not bool or (size is not None and (type(size) is not int or size < 0))):
        raise HTTPException(502, "Invalid artifact metadata.")
    if owner.get("id", run_id) != run_id or owner.get("repository_id", repo_id) != repo_id:
        raise HTTPException(409, "Artifact workflow run or repository mismatch.")
    return {key: raw.get(key) for key in ("id", "name", "expired", "expires_at", "size_in_bytes")}
