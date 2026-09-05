"""Tests for the mirror-PR auto-close in the autonomous maintainer (W5.4).

The maintainer talks to the GitHub API; these tests pin the close
logic with a fake gh_api - no network, no tokens. The scenario is real:
canonical landings ("Land GitHub PR #N on canonical GitLab main") leave
the GitHub mirror PR open, and a human closes it by hand. This is the
automation of that hand-work, and these tests keep it narrow: only PRs
whose landing commit exists get closed, failures are recorded not
raised, everything else is untouched.
"""

import importlib.util
import pathlib
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(relpath, name):
    """Load by path, the repo convention for scripts without packages."""
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


maintainer = _load("scripts/autonomous_maintainer.py", "maintainer_mirror_close")


def _commit(message):
    return {"commit": {"message": message}}


class FakeApi:
    """Records calls; serves canned responses for the paths used."""

    def __init__(self, commits):
        self.commits = commits
        self.calls = []

    def __call__(self, method, path, token, payload=None):
        self.calls.append((method, path, payload))
        if method == "GET" and "/commits" in path:
            return self.commits
        if method == "GET" and "/comments" in path:
            return []
        if method == "PATCH" and "/pulls/" in path:
            return {"number": 1, "state": "closed"}
        if method == "POST" and "/comments" in path:
            return {"id": 1}
        raise AssertionError(f"unexpected call: {method} {path}")


class CloseLandedMirrorTests(unittest.TestCase):
    def test_closes_exactly_the_landed_prs(self):
        commits = [
            _commit("Land GitHub PR #10 on canonical GitLab main"),
            _commit("Land GitHub PR #11 on canonical GitLab main"),
            _commit("some other commit"),
        ]
        open_prs = [{"number": 10}, {"number": 12}]
        fake = FakeApi(commits)
        with patch.object(maintainer, "gh_api", fake):
            rows = maintainer.close_landed_mirror_prs("o/r", "t", "main", open_prs)
        self.assertEqual([r["pr"] for r in rows], [10])
        self.assertEqual(rows[0]["action"], "closed")
        patches = [c for c in fake.calls if c[0] == "PATCH" and "/pulls/" in c[1]]
        self.assertEqual([p[1] for p in patches], ["repos/o/r/pulls/10"])
        self.assertEqual(patches[0][2], {"state": "closed"})
        # a pointer comment lands on the closed PR
        posts = [c for c in fake.calls if c[0] == "POST" and "/comments" in c[1]]
        self.assertEqual([p[1] for p in posts], ["repos/o/r/issues/10/comments"])
        self.assertIn("landed on the canonical", posts[0][2]["body"])

    def test_no_landing_commits_means_no_closes(self):
        fake = FakeApi([_commit("regular commit"), _commit("another one")])
        with patch.object(maintainer, "gh_api", fake):
            rows = maintainer.close_landed_mirror_prs("o/r", "t", "main", [{"number": 5}])
        self.assertEqual(rows, [])
        self.assertEqual([c for c in fake.calls if c[0] == "PATCH"], [])

    def test_close_failure_is_recorded_not_raised(self):
        commits = [_commit("Land GitHub PR #7 on canonical GitLab main")]

        def failing(method, path, token, payload=None):
            if method == "PATCH":
                raise maintainer.ApiError(500, method, path, "boom")
            if method == "GET" and "/commits" in path:
                return commits
            if method == "GET" and "/comments" in path:
                return []
            raise AssertionError(f"unexpected call: {method} {path}")

        with patch.object(maintainer, "gh_api", failing):
            rows = maintainer.close_landed_mirror_prs("o/r", "t", "main", [{"number": 7}])
        self.assertEqual(rows[0]["pr"], 7)
        self.assertEqual(rows[0]["action"], "close_failed")

    def test_non_integer_and_missing_numbers_are_skipped(self):
        commits = [_commit("Land GitHub PR #10 on canonical GitLab main")]
        fake = FakeApi(commits)
        with patch.object(maintainer, "gh_api", fake):
            rows = maintainer.close_landed_mirror_prs(
                "o/r", "t", "main", [{"number": "10"}, {}, {"number": None}]
            )
        self.assertEqual(rows, [])
        self.assertEqual([c for c in fake.calls if c[0] == "PATCH"], [])


if __name__ == "__main__":
    unittest.main()
