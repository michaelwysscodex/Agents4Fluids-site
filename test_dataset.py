import json
from pathlib import Path
import unittest
from unittest.mock import patch

from validate import validate
from paper_transport import assemble
from submit import submit


class Dataset(unittest.TestCase):
    def setUp(self):
        self.item = json.loads(Path("example.json").read_text())
        self.paper = self.item["paper"]

    def test_inventory(self):
        self.paper["observations"].pop()
        self.assertEqual(validate(json.dumps(self.item)), "coverage")
        self.paper["dataset"]["sources"][0]["excluded"] = 1
        self.assertEqual(validate(json.dumps(self.item)), "exclusion-reason")
        self.paper["dataset"]["sources"][0]["reason"] = "Duplicate in row 2"
        self.assertEqual(validate(json.dumps(self.item)), "ready")

    def test_references(self):
        row = self.paper["observations"][0]
        row["source_id"] = "missing"
        self.assertEqual(validate(json.dumps(self.item)), "source")
        row["condition_id"] = "missing"
        self.assertEqual(validate(json.dumps(self.item)), "conditions")
        del self.paper["dataset"]
        self.assertEqual(validate(json.dumps(self.item)), "schema")

    def test_multipart(self):
        self.paper["doi"] = "10.1234/mock"
        comments = {}
        issue = dict(number=2, user=dict(id=1), url="issue")
        self.paper["title"] = "é" * 22000

        def fake_api(path, method, **data):
            if path.endswith("/comments"):
                index = len(comments) + 1
                comments[index] = dict(user=dict(id=1), issue_url="issue", **data)
                return dict(id=index)
            issue.update(data)
            return issue

        def gh(cmd, **opts):
            if cmd[-1] == "user":
                return b'{"id":1}'
            if "--paginate" in cmd:
                return ""
            return json.dumps(comments[int(cmd[-1].split("/")[-1])]).encode()

        with patch("submit.api", side_effect=fake_api), patch("time.sleep"), patch(
                "subprocess.check_output", side_effect=gh):
            submit(self.item)
            self.assertGreater(len(comments), 1)
            self.assertEqual(json.loads(assemble(issue)), self.item)
            self.assertEqual(validate(assemble(issue)), "ready")
            comments[1]["user"]["id"] = 2
            self.assertRaises(ValueError, assemble, issue)
            comments[1]["user"]["id"] = 1
            comments[1]["body"] = "```text\nchanged\n```"
            self.assertRaises(ValueError, assemble, issue)
