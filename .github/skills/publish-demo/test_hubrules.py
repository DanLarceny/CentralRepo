import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import hubrules as hub


ROOT = Path(__file__).resolve().parents[3]
CONFIRMED = f"- [x] {hub.OWNERSHIP_TEXT}"


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        rules = (ROOT / hub.RULES_FILE).read_text(encoding="utf-8").replace(
            "allow_self_approval = true", "allow_self_approval = false")
        (self.root / hub.RULES_FILE).write_text(rules, encoding="utf-8")
        self.rules = hub.load_rules(self.root / hub.RULES_FILE)
        self.catalogue = self.root / self.rules["hub"]["catalogue_path"]
        self.catalogue.parent.mkdir()
        self.log = self.root / "fake-api.json"
        env = patch.dict(os.environ, {"HUB_FAKE_API": str(self.log), "GITHUB_OUTPUT": "",
                                     "GITHUB_REPOSITORY": "test/fork"})
        env.start()
        self.addCleanup(env.stop)
        self.fields = {
            "demo-name": "Original demo", "project": "Shared project", "description": "Original summary",
            "repository": "https://github.com/example/original", "backup-owner": "backup",
            "pod": "FSI", "industries": "Banking", "products": "Foundry", "scenarios": "Case triage",
            "owner": "DanLarceny", "video": "https://example.com/video", "tags": "Useful label",
        }
        normalized = hub.normalise(self.fields, self.rules)
        result = hub.check(normalized, self.rules, [])
        self.assertFalse(result["errors"])
        self.original = hub.to_entry(normalized, result, 1, "grumpyLah")
        self.original["repositoryUrls"].append("https://github.com/example/secondary")
        self.original["unrelated"] = {"flag": True}
        self.original["submission"]["custom"] = "preserve"
        self.other = {"id": "other-id", "name": "Other demo", "repositoryUrls": "https://github.com/example/else"}
        self.save([self.original, self.other, {"id": "fake", "sample": True}])

    def save(self, entries):
        self.catalogue.write_text(json.dumps(entries), encoding="utf-8")

    def load(self):
        return json.loads(self.catalogue.read_text(encoding="utf-8"))

    def values(self, **extra):
        return {"submission-type": "Edit demo", "original-catalog-id": self.original["id"],
                "ownership-confirmation": CONFIRMED, "description": "Revised summary", **extra}

    def run_issue(self, values, *, sender="grumpyLah", author="review-requester", check=False, state="open",
                  body=None):
        event = self.root / "event.json"
        event.write_text(json.dumps({
            "issue": {"number": 9, "body": hub.render_issue_body(values, self.rules) if body is None else body,
                      "labels": [{"name": "demo-submission"}], "state": state, "user": {"login": author}},
            "label": {"name": "approved"}, "sender": {"login": sender},
        }), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as output:
            (hub.cmd_check if check else hub.cmd_approve)(
                argparse.Namespace(event=event, repo="test/fork", root=self.root))
        return output.getvalue()

    def test_legacy_add_and_publish_skill_prefill(self):
        values = {**self.fields, "demo-name": "New demo", "repository": "https://github.com/example/new",
                  "owner": "", "prerequisites": ["One, with details", "Two"]}
        legacy_rules = {**self.rules, "fields": [f for f in self.rules["fields"] if f["id"] not in
                                                {"submission-type", "original-catalog-id"}]}
        legacy_body = hub.render_issue_body(values, legacy_rules)
        self.assertIn("ok=true", self.run_issue({}, body=legacy_body, check=True))
        self.assertIn("operation=add", self.run_issue({}, body=legacy_body))
        self.assertEqual(self.load()[-1]["owner"], "review-requester")
        query = parse_qs(urlsplit(hub.prefill_url(values, self.rules)).query)
        self.assertEqual(query["prerequisites"], ["One, with details\nTwo"])
        self.assertNotIn("original-catalog-id", query)
        self.assertNotIn("ownership-confirmation", query)
        explicit = {**values, "demo-name": "Another new demo", "repository": "https://github.com/example/another",
                    "submission-type": "New demo"}
        self.assertIn("operation=add", self.run_issue(explicit))

    def test_edit_stable_id_secondary_repository_and_unrelated_metadata(self):
        values = self.values(**{"demo-name": "Renamed", "repository": "https://github.com/example/renamed",
                                "video": "[clear]"})
        self.assertIn("ok=true", self.run_issue(values, check=True))
        self.assertEqual(self.load()[0], self.original)
        self.assertIn("operation=update", self.run_issue(values))
        result = self.load()
        updated = result[0]
        self.assertEqual(result[1], self.other)
        self.assertEqual(len(result), 3)
        self.assertEqual(updated["id"], self.original["id"])
        self.assertEqual(updated["name"], "Renamed")
        self.assertEqual(updated["owner"], self.original["owner"])
        self.assertEqual(updated["tags"], self.original["tags"])
        self.assertEqual(updated["solutionAreas"], self.original["solutionAreas"])
        self.assertEqual(updated["repositoryUrls"], ["https://github.com/example/renamed",
                                                    "https://github.com/example/secondary"])
        self.assertEqual(updated["unrelated"], {"flag": True})
        self.assertEqual(updated["videoUrl"], "")
        self.assertEqual(updated["submission"]["issue"], 1)
        self.assertEqual(updated["submission"]["custom"], "preserve")
        self.assertEqual(updated["submission"]["lastUpdate"]["issue"], 9)

    def test_legacy_update_requires_real_missing_details_and_preserves_aliases(self):
        self.save([{"id": "legacy", "name": "Legacy", "description": "Old summary", "owner": "old-owner",
                    "repositoryUrls": ["https://github.com/example/legacy"], "products": "Foundry, Azure AI Search",
                    "useCase": "Old usage", "prerequisites": "One, with details\nTwo"}])
        values = self.values(**{"original-catalog-id": "legacy", "use-case": "Updated usage"})
        self.assertIn("ok=false", self.run_issue(values, check=True))
        values.update(project="Legacy project", **{"backup-owner": "backup"}, pod="FSI",
                      industries="Banking", scenarios="Case triage")
        self.assertIn("operation=update", self.run_issue(values))
        updated = self.load()[0]
        self.assertEqual(updated["owner"], "old-owner")
        self.assertEqual(updated["prerequisites"], "One, with details\nTwo")
        self.assertEqual(updated["products"], "Foundry, Azure AI Search")
        self.assertEqual(updated["useCase"], "Updated usage")

    def test_invalid_targets_duplicates_and_invalid_inputs_do_not_write(self):
        for values in (
            self.values(**{"original-catalog-id": ""}),
            self.values(**{"original-catalog-id": "missing"}),
            self.values(**{"original-catalog-id": "fake"}),
            self.values(**{"submission-type": "New demo"}),
            self.values(**{"demo-name": "Other demo"}),
            self.values(repository="https://github.com/EXAMPLE/else.git"),
            self.values(pod="[clear]"),
            self.values(**{"ownership-confirmation": CONFIRMED.replace("[x]", "[ ]")}),
            self.values(description=" ".join(["word"] * 51)),
            self.values(description=""),
            {**self.fields, "demo-name": "Other demo", "repository": "https://github.com/example/new"},
        ):
            with self.subTest(values=values):
                self.assertIn("ok=false", self.run_issue(values))
                self.assertEqual(self.load()[0], self.original)
        self.save([self.original, dict(self.original), self.other])
        self.assertIn("ok=false", self.run_issue(self.values()))
        self.assertEqual(self.load()[:2], [self.original, self.original])

    def test_panel_and_current_proposed_owner_protections(self):
        values = self.values(owner="khaiprograms")
        for sender, author, state in (
            ("not-on-panel", "requester", "open"),
            ("danlarceny", "requester", "open"),
            ("KHAIPROGRAMS", "requester", "open"),
            ("grumpyLah", "grumpyLah", "open"),
            ("grumpyLah", "requester", "closed"),
        ):
            with self.subTest(sender=sender):
                self.assertIn("ok=false", self.run_issue(values, sender=sender, author=author, state=state))
                self.assertEqual(self.load()[0], self.original)
        self.assertIn("operation=update", self.run_issue(values))

    def test_known_heading_cannot_override_an_existing_value(self):
        values = self.values(description="### Original Catalog ID\n\nother-id")
        self.assertIn("ok=false", self.run_issue(values, check=True))
        self.assertIn("ok=false", self.run_issue(values))
        self.assertEqual(self.load()[0], self.original)

    def test_unchanged_edit_is_not_ready_or_written(self):
        values = self.values(description=self.original["description"], repository=self.original["repositoryUrl"])
        self.assertIn("ok=false", self.run_issue(values, check=True))
        self.assertIn("ok=false", self.run_issue(values))
        self.assertEqual(self.load()[0], self.original)

    def test_ambiguous_legacy_ownership_needs_confirmation_and_cannot_self_approve(self):
        self.original["owner"] = ["@DanLarceny", "another-owner"]
        self.save([self.original])
        self.assertIn("ok=false", self.run_issue(self.values(), check=True))
        self.assertIn("ok=false", self.run_issue(self.values(owner="new-owner"), sender="danlarceny"))
        self.assertEqual(self.load()[0], self.original)


if __name__ == "__main__":
    unittest.main()
