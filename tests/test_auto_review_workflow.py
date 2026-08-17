import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "auto-review.yml"
POLICY = ROOT / "config" / "auto-review-policy.json"
DOC = ROOT / "docs" / "auto-review.md"


class AutoReviewWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.policy = json.loads(POLICY.read_text(encoding="utf-8"))
        cls.doc = DOC.read_text(encoding="utf-8")

    def test_policy_has_narrow_opt_in_boundary(self):
        self.assertEqual(self.policy["trusted_author"], "GH-LS2023")
        self.assertEqual(self.policy["base_branch"], "main")
        self.assertEqual(self.policy["head_prefix"], "agent/")
        self.assertEqual(self.policy["title_prefix"], "[auto-review]")

    def test_workflow_waits_for_successful_tests(self):
        self.assertIn("workflow_run:", self.workflow)
        self.assertIn("workflows:", self.workflow)
        self.assertIn("- tests", self.workflow)
        self.assertIn("GITHUB_EVENT_PATH", self.workflow)
        self.assertIn('upstream_event}" != "pull_request"', self.workflow)
        self.assertIn('upstream_conclusion}" != "success"', self.workflow)
        self.assertIn('AUTO_REVIEW_ENABLED}" != "true"', self.workflow)
        self.assertIn("AUTO_REVIEW_ENABLED: ${{ vars.COSMOS_AUTO_REVIEW_ENABLED }}", self.workflow)
        self.assertNotIn("if: >-", self.workflow)
        self.assertIn("HEAD_SHA", self.workflow)

    def test_workflow_has_write_review_only_and_no_untrusted_checkout(self):
        self.assertIn("pull-requests: write", self.workflow)
        self.assertIn("contents: read", self.workflow)
        self.assertNotIn("pull_request_target", self.workflow)
        self.assertNotIn("actions/checkout", self.workflow)
        self.assertNotIn("COSMOS_REVIEWER_TOKEN", self.workflow)
        self.assertNotIn("--merge", self.workflow)

    def test_workflow_checks_author_source_branch_title_and_draft(self):
        for marker in (
            "trusted_author",
            "head_repo",
            "head_prefix",
            "title_prefix",
            'if [[ "${draft}" == "true" ]]',
            "--approve",
        ):
            self.assertIn(marker, self.workflow)

    def test_docs_describe_enablement_and_rollback(self):
        for marker in (
            "COSMOS_AUTO_REVIEW_ENABLED=true",
            "Allow GitHub Actions to create and approve pull requests",
            "GITHUB_TOKEN",
            "workflow_run",
            "auto-review.yml",
        ):
            self.assertIn(marker, self.doc)


if __name__ == "__main__":
    unittest.main()
