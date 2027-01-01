import json
import os
from datetime import datetime, timezone
import unittest
from unittest.mock import patch, Mock

from api_client import relay
import community as c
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
