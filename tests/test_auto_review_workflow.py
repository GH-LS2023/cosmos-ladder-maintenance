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

    def test_policy_has_narrow_opt_in_and_squash_only_boundary(self):
        self.assertEqual(self.policy["trusted_author"], "GH-LS2023")
        self.assertEqual(self.policy["base_branch"], "main")
        self.assertEqual(self.policy["head_prefix"], "agent/")
        self.assertEqual(self.policy["title_prefix"], "[auto-review]")
        self.assertEqual(self.policy["merge_method"], "squash")

    def test_workflow_waits_for_exact_successful_test_run(self):
        for marker in (
            "workflow_run:",
            "- tests",
            "GITHUB_EVENT_PATH",
            'upstream_event}" != "pull_request"',
            'upstream_conclusion}" != "success"',
            "UPSTREAM_RUN_ID",
            "actions/runs/${UPSTREAM_RUN_ID}",
            "verified_sha",
        ):
            self.assertIn(marker, self.workflow)

    def test_workflow_uses_trusted_default_branch_policy_only(self):
        self.assertIn("actions: read", self.workflow)
        self.assertIn("pull-requests: write", self.workflow)
        self.assertIn("contents: write", self.workflow)
        self.assertNotIn("pull_request_target", self.workflow)
        self.assertNotIn("actions/checkout", self.workflow)
        self.assertNotIn("COSMOS_REVIEWER_TOKEN", self.workflow)
        self.assertIn("contents/${POLICY_PATH}?ref=${DEFAULT_BRANCH}", self.workflow)

    def test_workflow_rechecks_all_pr_gates_after_review(self):
        for marker in (
            "pr_after_review",
            "current_state",
            "current_author",
            "current_base",
            "current_head_ref",
            "current_head_repo",
            "current_head_sha",
            "current_title",
            "current_draft",
            "approval_count",
            "comparison_status",
            "merge_commit_sha}...${DEFAULT_BRANCH}",
        ):
            self.assertIn(marker, self.workflow)

    def test_merge_is_explicitly_enabled_squash_only_and_sha_bound(self):
        for marker in (
            "AUTO_REVIEW_ENABLED: ${{ vars.COSMOS_AUTO_REVIEW_ENABLED }}",
            "AUTO_MERGE_ENABLED: ${{ vars.COSMOS_AUTO_MERGE_ENABLED }}",
            'AUTO_MERGE_ENABLED}" != "true"',
            "gh pr review",
            "gh pr merge",
            "--squash",
            "--match-head-commit",
        ):
            self.assertIn(marker, self.workflow)
        self.assertNotIn("--admin", self.workflow)
        self.assertNotIn("--merge", self.workflow)

    def test_docs_describe_independent_switches_and_rollback(self):
        for marker in (
            "COSMOS_AUTO_REVIEW_ENABLED=true",
            "COSMOS_AUTO_MERGE_ENABLED=true",
            "Allow GitHub Actions to create and approve pull requests",
            "GITHUB_TOKEN",
            "workflow_run",
            "--match-head-commit",
            "回滚",
        ):
            self.assertIn(marker, self.doc)


if __name__ == "__main__":
    unittest.main()
