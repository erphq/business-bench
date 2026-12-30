import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import release


class Gate(unittest.TestCase):
    def setUp(self):
        self.runs = []
        self.jobs = []
        self.statuses = []
        for i, (path, (event, names)) in enumerate(release.REQUIRED.items(), 1):
            success = dict(status="completed", conclusion="success")
            self.runs.append(dict(**success, id=i, path=path, head_sha="abc", head_branch="main",
                                  event=event, run_attempt=1, check_suite_id=i,
                                  head_repository=dict(full_name=release.REPO)))
            self.jobs.extend(dict(**success, name=name, app=dict(id=15368), check_suite=dict(id=i))
                             for name in names)
        self.enterContext(patch.object(release, "gh", self.api))

    def api(self, path):
        if path.startswith("actions/"):
            return dict(total_count=len(self.runs), workflow_runs=self.runs)
        if path.endswith("status?per_page=100"):
            return dict(total_count=len(self.statuses), statuses=self.statuses)
        return dict(total_count=len(self.jobs), check_runs=self.jobs)

    def test_complete(self):
        self.assertEqual(release.eligible("abc"), (1, 1))
        self.assertIsNone(release.eligible("other"))

    def test_missing_or_pending(self):
        self.jobs[-1]["status"] = "in_progress"
        self.assertIsNone(release.eligible("abc"))
        self.jobs.pop()
        self.assertIsNone(release.eligible("abc"))

    def test_unrelated_failure(self):
        self.jobs.append(dict(status="completed", conclusion="failure"))
        self.assertIsNone(release.eligible("abc"))
        self.jobs.pop()
        self.statuses.append(dict(state="pending"))
        self.assertIsNone(release.eligible("abc"))

    def test_wrong_trigger(self):
        self.runs[0]["event"] = "pull_request"
        self.assertIsNone(release.eligible("abc"))

    def test_stale_upload(self):
        with patch.object(release, "download", return_value=678), \
             patch.object(release, "active", return_value="old"), \
             patch.object(release, "head", return_value="new"), patch.object(release, "wrangler") as cli:
            with self.assertRaisesRegex(RuntimeError, "changed"):
                release.release(dict(sha="abc", version="candidate", previous="old"), (1, 1), None)
            cli.assert_not_called()

    def test_reject_bad_artifacts(self):
        for name in ["dist/../escape", "wrangler.jsonc", ".env"]:
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                data = io.BytesIO()
                with zipfile.ZipFile(data, "w") as z:
                    z.writestr(name, b"{}")
                with patch.object(release, "ROOT", Path(__file__).resolve().parents[1]):
                    with self.assertRaises(ValueError):
                        release.unpack(data.getvalue(), Path(tmp))


if __name__ == "__main__":
    unittest.main()
