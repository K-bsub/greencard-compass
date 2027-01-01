"""Things that must never be committed."""

import re
import subprocess

from tests.conftest import ROOT

TOKEN = re.compile(rb"gh[oprsu]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def test_no_github_tokens():
    # --others: new files too, so this can fail before they are committed
    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    found = [f for f in files if f and (ROOT / f).is_file() and TOKEN.search((ROOT / f).read_bytes())]
    assert not found


def test_local_settings_are_not_committed():
    assert not git("ls-files", ".claude")


def test_notes_about_people_are_not_committed():
    assert not git("ls-files", "user-test-notes")
    assert git("check-ignore", "user-test-notes/person-1.md")


def test_every_package_has_an_exact_version():
    for name in ("requirements.txt", "requirements-dev.txt"):
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith(("#", "-r ")):
                assert "==" in line, f"{name}: {line}"
