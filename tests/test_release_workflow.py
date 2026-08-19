import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
DOC = ROOT / "docs" / "v6-delivery-release.md"


class ReleaseWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.doc = DOC.read_text(encoding="utf-8")

    def test_release_requires_version_tag_and_matching_contract(self):
        for marker in (
            'tags:',
            '- "v*"',
            "github.ref_type == 'tag'",
            "metadata_version",
            "code_version",
            "GITHUB_REF_NAME",
        ):
            self.assertIn(marker, self.workflow)

    def test_release_retests_archives_and_hashes_exact_commit(self):
        for marker in (
            "python -m unittest discover -s tests -v",
            "git archive",
            '"${GITHUB_SHA}"',
            "sha256sum",
            "dist/SHA256SUMS",
            "dist/provenance.json",
        ):
            self.assertIn(marker, self.workflow)

    def test_release_attests_and_publishes_without_checkout_credentials(self):
        for marker in (
            "contents: write",
            "id-token: write",
            "attestations: write",
            "persist-credentials: false",
            "actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
            "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
            "actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6",
            "COSMOS_ATTESTATIONS_ENABLED",
            "gh release create",
            "--verify-tag",
        ):
            self.assertIn(marker, self.workflow)

    def test_docs_define_release_and_rollback_evidence(self):
        for marker in (
            "COSMOS_AUTO_MERGE_ENABLED=true",
            "--match-head-commit",
            "SHA256SUMS",
            "provenance",
            "COSMOS_ATTESTATIONS_ENABLED=true",
            "回滚",
        ):
            self.assertIn(marker, self.doc)


if __name__ == "__main__":
    unittest.main()
