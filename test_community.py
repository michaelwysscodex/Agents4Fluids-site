import json
import os
from datetime import datetime, timezone
import unittest
from unittest.mock import patch, Mock

from api_client import relay
import community as c
from paper_transport import digest
from test_scientific import example


class Intake(unittest.TestCase):
    def setUp(self):
        self.item = example()
        self.issue = dict(number=7, user={"id": 12, "type": "User", "login": "Reader"},
                          title="[Paper] 10.1234/Test", body=json.dumps(self.item), state="open")
        self.lookup = lambda doi: {"DOI": doi, "title": [self.item["paper"]["title"]],
                                   "author": [{"family": "Smith"}], "issued": {"date-parts": [[2020]]}}

    def screen(self, **kwargs):
        return c.screen(self.issue, lookup=self.lookup, **kwargs)

    def test_ingestion(self):
        status, record = self.screen()
        self.assertEqual((status, record["contributor"]), ("ready", "reader"))
        self.assertEqual(record["status"], "unreviewed")
        now = datetime.now(timezone.utc)
        entries = []
        self.assertEqual(c.add(record, entries, {"10.1234/test"}, now), "duplicate")
        self.assertEqual(c.add(record, entries, set(), now), "accepted")
        self.assertEqual(c.add(record, entries, set(), now), "frozen")
        self.assertEqual(c.add(dict(record, issue=8), entries, set(), now), "duplicate")
        self.assertEqual(entries[0]["observations"], 2)
        self.assertEqual(entries[0]["papers"], 1)
        self.assertRegex(entries[0]["record"], r"^datasets/[a-f0-9]{64}\.json$")
        recent = [dict(entries[0], issue=100+i, doi="other", paper_id="other") for i in range(25)]
        self.assertEqual(c.add(record, recent, set(), now), "daily-limit")

    def test_relay(self):
        self.issue["body"] = json.dumps(dict(a4f_submitter=dict(login="Author", id=99),
                                             submission=self.item))
        self.assertEqual(self.screen()[0], "identity")
        self.issue["user"]["id"] = c.OWNER
        self.assertEqual(self.screen(account=lambda path: dict(id=2))[0], "identity")
        status, data = self.screen(account=lambda path: dict(id=99, login="Author", type="User"))
        self.assertEqual(status, "ready")
        self.assertEqual(data["github_id"], 99)
        self.assertEqual(data["contributor"], "author")

    def anonymous(self):
        self.issue["user"] = {"id": c.OWNER, "login": "service", "type": "User"}
        return {"a4f_anonymous": {"receipt_hash": "a" * 64}, "submission": self.item}

    def test_anon_relay_and_daily_limit(self):
        envelope = self.anonymous()
        self.item["credit"] = dict(agent="Codex", family="GPT", version="GPT-6")
        self.issue["body"] = "```json\n" + json.dumps(envelope) + "\n```"
        status, record = self.screen(account=lambda _: self.fail("No identity lookup expected"))
        self.assertEqual(status, "ready")
        self.assertEqual(record["credit"], self.item["credit"])
        now = datetime.now(timezone.utc)
        entries = []
        self.assertEqual(c.add(record, entries, set(), now), "accepted")
        for result in (record, entries[0]):
            self.assertIs(result["anonymous"], True)
            self.assertIsNone(result["github_id"])
            self.assertEqual(result["contributor"], "anonymous")
            self.assertNotIn("receipt_hash", result)
            self.assertNotIn("a" * 64, json.dumps(result))
            self.assertNotIn("service", json.dumps(result))
        self.assertEqual(c.add(dict(record, issue=9), entries, set(), now), "duplicate")
        recent = [dict(entries[0], issue=100+i, doi="other", paper_id="other") for i in range(25)]
        self.assertEqual(c.add(record, recent, set(), now), "accepted")
        self.assertEqual(c.add(dict(record, github_id=c.OWNER), [], set(), now), "identity")
        self.assertEqual(c.add(dict(record, anonymous=False), [], set(), now), "identity")

    def test_anon_rejects_impersonation_and_malformed_receipts(self):
        envelope = self.anonymous()
        self.issue["body"] = json.dumps(envelope)
        self.issue["user"]["id"] = 12
        self.assertEqual(self.screen()[0], "identity")
        self.issue["user"]["id"] = c.OWNER
        for receipt in (None, {}, {"receipt_hash": 1}, {"receipt_hash": "f" * 63},
                        {"receipt_hash": "G" * 64}, {"receipt_hash": "a" * 64, "login": "leak"}):
            self.issue["body"] = json.dumps(dict(envelope, a4f_anonymous=receipt))
            self.assertEqual(self.screen()[0], "identity")
        self.issue["body"] = json.dumps(dict(envelope, a4f_submitter={}))
        self.assertEqual(self.screen()[0], "identity")
        self.issue["body"] = json.dumps(envelope)
        self.issue["title"] = "[Paper] 10.1234/other"
        self.assertEqual(self.screen()[0], "title")
        self.issue["title"] = "[Paper] 10.1234/Test"
        self.item["paper"]["observations"].pop()
        self.issue["body"] = json.dumps(envelope)
        self.assertEqual(self.screen()[0], "coverage")

    def test_anon_multipart_binds_manifest_to_receipt(self):
        raw = json.dumps(self.anonymous())
        self.issue["url"] = "https://api.github.com/repos/" + c.REPO + "/issues/7"
        manifest = dict(a4f_parts=[12, 13], sha256=digest(raw))
        def comment(part):
            return json.dumps(dict(user=self.issue["user"], issue_url=self.issue["url"],
                                   body="```text\n" + part + "\n```"))
        for fields, expected in [({}, "identity"), ({"receipt_hash": "b" * 64}, "identity"),
                                 ({"receipt_hash": "a" * 64}, "ready")]:
            self.issue["body"] = json.dumps(dict(manifest, **fields))
            with patch("paper_transport.subprocess.check_output",
                       side_effect=[comment(raw[:60]), comment(raw[60:])]):
                status, data = self.screen()
            self.assertEqual(status, expected)
            if status == "ready":
                self.assertTrue(data["anonymous"])
                self.assertEqual(data["credit"], self.item["credit"])

    def test_real_login_named_anonymous_is_still_credited(self):
        self.issue["user"]["login"] = "anonymous"
        status, record = self.screen()
        self.assertEqual(status, "ready")
        self.assertEqual(record["github_id"], 12)
        self.assertNotIn("anonymous", record)

    def test_hold(self):
        self.issue["title"] = "[Paper] wrong"
        self.assertEqual(self.screen()[0], "title")
        self.issue["body"] = "{}"
        self.assertEqual(self.screen()[0], "envelope")
        self.issue["state"] = "closed"
        self.assertEqual(self.screen()[0], "issue")

    def test_client_scope(self):
        def response(data, code, scope):
            from io import BytesIO
            stream = BytesIO(json.dumps(data).encode())
            stream.status = code
            stream.headers = {"X-OAuth-Scopes": scope}
            return stream
        base = "https://agents4fluids-submit.test.workers.dev"
        opener = Mock()
        url = "https://github.com/" + c.REPO + "/issues/12"
        with patch.dict(os.environ, A4F_API_URL=base, A4F_SUBMIT_TOKEN="ghp_"+"a"*36):
            opener.open.return_value = response({}, 200, "repo")
            self.assertRaises(ValueError, relay, self.item, opener=opener)
            opener.open.assert_called_once()
            opener.open.side_effect = [response({"type":"User"}, 200, ""),
                                       response(dict(issue=12, status="queued", url=url), 202, "")]
            self.assertEqual(relay(self.item, opener=opener), url)
            self.assertEqual(opener.open.call_args.args[0].full_url, base+"/v1/submit")
