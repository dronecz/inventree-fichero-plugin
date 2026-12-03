#!/usr/bin/env python3
"""Update a Docker Compose deployment to the latest stable Fichero release."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

REPOSITORY = "dronecz/inventree-fichero-plugin"
API = f"https://api.github.com/repos/{REPOSITORY}"
PACKAGE = "inventree-fichero-plugin"
PIN = re.compile(
    rb"(?m)^[ \t]*inventree-fichero-plugin[ \t]*@[ \t]*"
    rb"git\+https://github\.com/dronecz/inventree-fichero-plugin\.git@"
    rb"(?P<sha>[0-9a-f]{40})(?=[ \t]*(?:\r?$|#))"
)
SHA = re.compile(r"[0-9a-f]{40}\Z")
SERVICE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*\Z")

INSPECT_PLUGIN = """\
import hashlib, importlib.metadata, json, os
data = open(os.environ['INVENTREE_PLUGIN_FILE'], 'rb').read()
dist = importlib.metadata.distribution('inventree-fichero-plugin')
origin = json.loads(dist.read_text('direct_url.json'))
print(json.dumps({'file_hash': hashlib.sha256(data).hexdigest(),
                  'commit': origin['vcs_info']['commit_id'],
                  'vcs': origin['vcs_info']['vcs'],
                  'url': origin['url'],
                  'version': dist.version}))
"""


def github(path):
    request = Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "inventree-fichero-release-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def latest_release():
    try:
        release = github("/releases/latest")
    except HTTPError as error:
        if error.code == 404:
            raise RuntimeError("No published stable GitHub release found, or the repository is unavailable") from error
        raise
    tag = release.get("tag_name")
    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise ValueError("GitHub did not return a published stable release")
    if not isinstance(tag, str) or not tag or len(tag) > 255:
        raise ValueError("GitHub returned an invalid release tag")
    obj = github("/git/ref/tags/" + quote(tag, safe=""))["object"]
    for _ in range(6):
        kind, sha = obj["type"], obj["sha"]
        if not isinstance(sha, str) or not SHA.fullmatch(sha):
            raise ValueError("GitHub returned an invalid Git object ID")
        if kind == "commit":
            return tag, sha
        if kind != "tag":
            raise ValueError(f"Release tag points to unsupported object type: {kind}")
        obj = github("/git/tags/" + sha)["object"]
    raise ValueError("Release tag nesting is too deep")


def pin_data(data):
    matches = list(PIN.finditer(data))
    if len(matches) != 1:
        raise ValueError("plugins.txt must contain exactly one Fichero entry pinned to a full commit")
    return matches[0]


def replace_file(path, expected, replacement):
    if path.is_symlink() or not path.is_file():
        raise ValueError("plugins.txt must be a regular file, not a symlink")
    info = path.stat()
    if path.read_bytes() != expected:
        raise RuntimeError("plugins.txt changed during the update; refusing to overwrite it")
    fd, name = tempfile.mkstemp(prefix=".fichero-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(replacement)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(name, info.st_mode & 0o7777)
        if hasattr(os, "chown"):
            os.chown(name, info.st_uid, info.st_gid)
        if path.read_bytes() != expected:
            raise RuntimeError("plugins.txt changed during the update; refusing to overwrite it")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class Compose:
    def __init__(self, project_dir, files):
        self.cwd = project_dir
        self.command = ["docker", "compose"]
        for file in files:
            self.command.extend(["-f", str(file)])

    def run(self, *args):
        try:
            result = subprocess.run(
                [*self.command, *args], cwd=self.cwd, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, check=True,
            )
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f"Docker Compose {' '.join(args[:3])} failed: {error.stderr.strip()}") from error
        return result.stdout.strip()

    def plugin_info(self, service):
        output = self.run(
            "exec", "-T", service, "sh", "-c",
            'if [ -n "$INVENTREE_PY_ENV" ]; then exec "$INVENTREE_PY_ENV/bin/python" -c "$1"; '
            'else exec python -c "$1"; fi',
            "fichero-inspect", INSPECT_PLUGIN,
        )
        return json.loads(output)

    def state(self, service):
        container = self.run("ps", "--all", "-q", service)
        if not re.fullmatch(r"[a-f0-9]{12,64}", container):
            raise RuntimeError(f"Expected exactly one container for {service}")
        result = subprocess.run(
            ["docker", "inspect", "--format",
             "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
             container],
            cwd=self.cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=30, check=True,
        )
        return result.stdout.strip()

    def verify(self, service, content, commit):
        info = self.plugin_info(service)
        if info.get("file_hash") != hashlib.sha256(content).hexdigest():
            raise RuntimeError(f"{service} does not see the specified plugins.txt")
        if info.get("vcs") != "git" or info.get("url") != f"https://github.com/{REPOSITORY}.git":
            raise RuntimeError(f"{service} is not installed from the expected GitHub repository")
        if info.get("commit") != commit:
            raise RuntimeError(f"{service} is not installed from commit {commit}")
        return info["version"]

    def wait_ready(self, service, content, commit, timeout):
        deadline = time.monotonic() + timeout
        last_error = "container has not become ready"
        while time.monotonic() < deadline:
            try:
                state = self.state(service)
                if state == "running healthy":
                    version = self.verify(service, content, commit)
                    print(f"{service}: healthy, version {version}, commit {commit}", flush=True)
                    return version
                if state.startswith(("exited ", "dead ")):
                    raise RuntimeError(f"{service} stopped during startup: {state}")
                last_error = f"{service}: {state}"
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, KeyError) as error:
                last_error = str(error)
            except RuntimeError as error:
                if "stopped during startup" in str(error):
                    raise
                last_error = str(error)
            time.sleep(5)
        raise RuntimeError(f"Timed out waiting for {service}: {last_error}")

    def recreate(self, service, content, commit, timeout):
        self.run("up", "-d", "--no-deps", "--no-build", "--force-recreate", service)
        return self.wait_ready(service, content, commit, timeout)


def update(compose, path, server, worker, timeout):
    old = path.read_bytes()
    match = pin_data(old)
    previous = match.group("sha").decode("ascii")
    tag, target = latest_release()
    versions = []
    for service in (server, worker):
        if compose.state(service) != "running healthy":
            raise RuntimeError(f"{service} must be running and healthy before updating")
        versions.append(compose.verify(service, old, previous))
    if versions[0] != versions[1]:
        raise RuntimeError("Server and worker have different installed plugin versions")
    if previous == target:
        print(f"Already running latest release {tag} ({target}).")
        return
    comparison = github(f"/compare/{previous}...{target}")
    if comparison.get("status") != "ahead":
        raise RuntimeError("Latest release is not a descendant of the installed commit; refusing update")
    new = old[:match.start("sha")] + target.encode("ascii") + old[match.end("sha"):]
    print(f"Updating to release {tag} ({target}); InvenTree will be stopped.", flush=True)
    try:
        compose.run("stop", worker, server)
        replace_file(path, old, new)
        server_version = compose.recreate(server, new, target, timeout)
        worker_version = compose.recreate(worker, new, target, timeout)
        if server_version != worker_version:
            raise RuntimeError("Server and worker installed different plugin versions")
    except Exception as error:
        print(f"Update failed: {error}. Attempting rollback.", file=sys.stderr, flush=True)
        try:
            compose.run("stop", worker, server)
            current = path.read_bytes()
            if current == new:
                replace_file(path, new, old)
            elif current != old:
                raise RuntimeError("plugins.txt changed; rollback cannot safely overwrite it")
            server_version = compose.recreate(server, old, previous, timeout)
            worker_version = compose.recreate(worker, old, previous, timeout)
            if server_version != worker_version:
                raise RuntimeError("Server and worker restored different plugin versions")
        except Exception as rollback_error:
            raise RuntimeError(
                f"Update failed: {error}; rollback failed: {rollback_error}. "
                "Check plugins.txt and both containers manually."
            ) from rollback_error
        raise RuntimeError(f"Update failed and the previous revision was restored: {error}") from error
    print(f"Updated both containers to {tag} ({target}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", type=Path, required=True, help="Compose project directory")
    parser.add_argument("--compose-file", action="append", required=True, help="Compose file; repeat for overrides")
    parser.add_argument("--plugins-file", type=Path, required=True, help="Host path to shared plugins.txt")
    parser.add_argument("--server", default="inventree-server")
    parser.add_argument("--worker", default="inventree-worker")
    parser.add_argument("--timeout", type=int, default=600, help="Startup timeout per container in seconds")
    args = parser.parse_args()
    if not all(SERVICE.fullmatch(name) for name in (args.server, args.worker)) or args.server == args.worker:
        parser.error("server and worker must be distinct valid Compose service names")
    if args.timeout < 1:
        parser.error("timeout must be positive")
    path = args.plugins_file.absolute()
    if path.is_symlink() or not path.is_file():
        parser.error("plugins-file must be an existing regular file, not a symlink")
    lock = path.with_name(path.name + ".fichero-update.lock")
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(fd, "w") as file:
                file.write(f"{os.getpid()}\n")
            update(Compose(args.project_dir, args.compose_file), path, args.server, args.worker, args.timeout)
        finally:
            lock.unlink()
    except (OSError, ValueError, KeyError, json.JSONDecodeError,
            subprocess.SubprocessError, RuntimeError) as error:
        print(f"Fichero update failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
