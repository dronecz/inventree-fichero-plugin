import hashlib
import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "fichero_release_updater", Path(__file__).parent / "scripts" / "update_fichero_release.py"
)
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)

OLD = "a" * 40
NEW = "b" * 40
OLD_FILE = (
    b"# Keep this comment\r\nother-plugin==2.0\r\n"
    b"inventree-fichero-plugin @ git+https://github.com/dronecz/"
    b"inventree-fichero-plugin.git@" + OLD.encode() + b" # pinned\r\n"
)


class FakeCompose:
    def __init__(self, path, fail_service=None, conflict=False):
        self.path = path
        self.fail_service = fail_service
        self.conflict = conflict
        self.calls = []

    def state(self, service):
        return "running healthy"

    def verify(self, service, content, commit):
        assert self.path.read_bytes() == content
        self.calls.append(("verify", service, commit))
        return "1.0"

    def run(self, *args):
        self.calls.append(args)

    def recreate(self, service, content, commit, timeout):
        self.calls.append(("recreate", service, commit))
        assert self.path.read_bytes() == content
        if service == self.fail_service and commit == NEW:
            if self.conflict:
                self.path.write_bytes(content + b"another-plugin\n")
            raise RuntimeError("startup failed")


@pytest.fixture
def release(monkeypatch):
    monkeypatch.setattr(updater, "latest_release", lambda: ("v1.1.0", NEW))
    monkeypatch.setattr(updater, "github", lambda path: {"status": "ahead"})


def test_update_recreates_both_and_preserves_other_entries(tmp_path, release):
    path = tmp_path / "plugins.txt"
    path.write_bytes(OLD_FILE)
    compose = FakeCompose(path)
    updater.update(compose, path, "server", "worker", 10)
    assert path.read_bytes() == OLD_FILE.replace(OLD.encode(), NEW.encode())
    assert compose.calls[-3:] == [
        ("stop", "worker", "server"), ("recreate", "server", NEW), ("recreate", "worker", NEW)
    ]


def test_failure_restores_old_pin_and_both_services(tmp_path, release):
    path = tmp_path / "plugins.txt"
    path.write_bytes(OLD_FILE)
    compose = FakeCompose(path, fail_service="worker")
    with pytest.raises(RuntimeError, match="previous revision was restored"):
        updater.update(compose, path, "server", "worker", 10)
    assert path.read_bytes() == OLD_FILE
    assert compose.calls[-3:] == [
        ("stop", "worker", "server"), ("recreate", "server", OLD), ("recreate", "worker", OLD)
    ]


def test_rollback_does_not_overwrite_concurrent_edits(tmp_path, release):
    path = tmp_path / "plugins.txt"
    path.write_bytes(OLD_FILE)
    compose = FakeCompose(path, fail_service="worker", conflict=True)
    with pytest.raises(RuntimeError, match="rollback cannot safely overwrite"):
        updater.update(compose, path, "server", "worker", 10)
    assert path.read_bytes().endswith(b"another-plugin\n")
    assert ("recreate", "server", OLD) not in compose.calls


def test_duplicate_pins_and_non_descendant_release_abort(tmp_path, release, monkeypatch):
    path = tmp_path / "plugins.txt"
    path.write_bytes(OLD_FILE + OLD_FILE)
    compose = FakeCompose(path)
    with pytest.raises(ValueError, match="exactly one"):
        updater.update(compose, path, "server", "worker", 10)
    assert not compose.calls
    path.write_bytes(OLD_FILE)
    monkeypatch.setattr(updater, "github", lambda path: {"status": "behind"})
    with pytest.raises(RuntimeError, match="not a descendant"):
        updater.update(compose, path, "server", "worker", 10)
    assert not any(call[0] == "stop" for call in compose.calls)


def test_resolves_annotated_release_tag(monkeypatch):
    objects = {
        "/releases/latest": {"tag_name": "v1.1.0", "draft": False, "prerelease": False},
        "/git/ref/tags/v1.1.0": {"object": {"type": "tag", "sha": OLD}},
        "/git/tags/" + OLD: {"object": {"type": "commit", "sha": NEW}},
    }
    monkeypatch.setattr(updater, "github", objects.__getitem__)
    assert updater.latest_release() == ("v1.1.0", NEW)


def test_container_verification_checks_origin_and_shared_file(tmp_path, monkeypatch):
    compose = updater.Compose(tmp_path, ["compose.yml"])
    info = {
        "file_hash": hashlib.sha256(OLD_FILE).hexdigest(),
        "commit": OLD,
        "vcs": "git",
        "url": "https://github.com/dronecz/inventree-fichero-plugin.git",
        "version": "1.0.4",
    }
    monkeypatch.setattr(compose, "plugin_info", lambda service: info)
    assert compose.verify("server", OLD_FILE, OLD) == "1.0.4"
    info["url"] = "https://github.com/other/project.git"
    with pytest.raises(RuntimeError, match="expected GitHub repository"):
        compose.verify("server", OLD_FILE, OLD)
    info["url"] = "https://github.com/dronecz/inventree-fichero-plugin.git"
    with pytest.raises(RuntimeError, match="specified plugins.txt"):
        compose.verify("server", b"different contents", OLD)


def test_no_release_or_unhealthy_container_does_not_stop_services(tmp_path, monkeypatch):
    path = tmp_path / "plugins.txt"
    path.write_bytes(OLD_FILE)
    compose = FakeCompose(path)
    monkeypatch.setattr(updater, "latest_release", lambda: (_ for _ in ()).throw(ValueError("no release")))
    with pytest.raises(ValueError, match="no release"):
        updater.update(compose, path, "server", "worker", 10)
    assert not compose.calls
    monkeypatch.setattr(updater, "latest_release", lambda: ("v1.1.0", NEW))
    monkeypatch.setattr(compose, "state", lambda service: "exited unhealthy")
    with pytest.raises(RuntimeError, match="running and healthy"):
        updater.update(compose, path, "server", "worker", 10)
    assert path.read_bytes() == OLD_FILE
    assert not compose.calls
