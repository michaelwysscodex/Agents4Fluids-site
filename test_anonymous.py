from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from anonymous_client import submit_anonymous
import feedback
from paper_transport import REPO
import submit
from test_scientific import example


def response(data, status=200):
    stream = BytesIO(json.dumps(data).encode())
    stream.status = status
    return stream


class Anonymous(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / 'candidate.a4f-receipt.json'
        self.candidate = self.path.with_name('candidate.json')
        self.item = example()
        self.candidate.write_text(json.dumps(self.item))
        self.origin = "https://agents4fluids-submit.test.workers.dev"
        self.env = patch.dict(os.environ, A4F_API_URL=self.origin, A4F_SUBMIT_TOKEN="do-not-send", GH_TOKEN="do-not-send")
        self.env.start()
        self.addCleanup(self.env.stop)
        self.reply = dict(issue=7, receipt="d"*64, status="queued",
                          url=f"https://github.com/{REPO}/issues/7")
        self.client = Mock()
        self.client.open.return_value = response(self.reply, 202)

    def run_cli(self, *more):
        out = StringIO()
        with redirect_stdout(out), patch("anonymous_client.build_opener",return_value=self.client), \
                patch("scientific.check",return_value=None), patch("submit.submit") as direct, \
                patch("api_client.relay") as credited:
            submit.main([str(self.candidate),"--anonymous","--publish",*more])
        direct.assert_not_called()
        credited.assert_not_called()
        self.assertNotIn(self.reply["receipt"], out.getvalue())
        self.assertIn(self.reply["url"], out.getvalue())
        return self.client.open.call_args.args[0]

    def test_public_submit_and_private_correction(self):
        req = self.run_cli()
        self.assertEqual(req.full_url, self.origin+"/v1/anonymous")
        self.assertIsNone(req.get_header("Authorization"))
        self.assertEqual(json.loads(req.data), self.item)
        self.assertNotIn(b"do-not-send", req.data)
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.client.open.return_value = response(self.reply, 202)
        repair = self.run_cli("--update","7")
        self.assertEqual(repair.full_url, req.full_url+"/7")
        self.assertEqual(repair.get_header("Authorization"), "Bearer " + self.reply["receipt"])
        self.assertNotIn(self.reply["receipt"].encode(), repair.data)
        self.assertNotIn(self.reply["receipt"], repair.full_url)
        self.assertRaises(ValueError,submit_anonymous,self.item,self.path,8,opener=self.client)
        with patch.dict(os.environ,A4F_API_URL=self.origin.replace(".test.",".other.")):
            self.assertRaises(ValueError,submit_anonymous,self.item,self.path,7,opener=self.client)
        self.assertRaises(ValueError,submit_anonymous,self.item,self.path,opener=self.client)
        with patch("scientific.check",return_value=None),patch("submit.submit") as direct:
            self.assertRaises(ValueError, submit.main, [str(self.candidate),"--publish"])
            direct.assert_not_called()
        self.assertEqual(self.client.open.call_count,2)

    def test_withhold_model(self):
        self.item["credit"] = dict(agent="Codex",family="GPT",version="GPT-6")
        self.candidate.write_text(json.dumps(self.item))
        req = self.run_cli("--no-model-credit")
        self.assertEqual(json.loads(req.data)["credit"],dict.fromkeys(self.item["credit"],"unknown"))
        self.assertEqual(json.loads(req.data)["paper"],self.item["paper"])

    def test_no_receipt_no_repair(self):
        self.assertRaises(FileNotFoundError,submit_anonymous,self.item,self.path,7,opener=self.client)
        self.client.open.assert_not_called()

    def test_refused_or_unexpected_response(self):
        self.client.open.side_effect = HTTPError(self.origin,429,"",{},response(dict(error="slow_down")))
        with self.assertRaisesRegex(ValueError, "slow_down"):
            submit_anonymous(self.item,self.path,opener=self.client)
        self.assertFalse(self.path.exists())
        self.client.open.side_effect = None
        self.client.open.return_value = response(dict(self.reply,url="https://example.invalid"),202)
        self.assertRaises(ValueError,submit_anonymous,self.item,self.path,opener=self.client)
        self.assertFalse(self.path.exists())

    def test_partial_upload_receipt_is_retained(self):
        data = dict(self.reply,error="incomplete_upload")
        data.pop("status")
        self.client.open.side_effect = HTTPError(self.origin,502,"",{},response(data))
        with self.assertRaisesRegex(ValueError, "Partial upload") as error:
            submit_anonymous(self.item,self.path,opener=self.client)
        self.assertNotIn(self.reply["receipt"],str(error.exception))
        self.assertEqual(json.loads(self.path.read_text())["receipt"],self.reply["receipt"])

    def test_feedback_is_public_and_bot_only(self):
        bot = dict(login="github-actions[bot]", id=41898282)
        accepted = dict(user=bot,body="Accepted automatically as **unreviewed**. More...")
        spoof = dict(accepted,user=dict(login="github-actions[bot]",id=8))
        hold = dict(user=bot,body="Held for review (citation). See guide.",created_at="2026-01-01T00:00:00Z")
        self.client.open.side_effect = [response([spoof]),response([hold,spoof]),
            response(dict(state="open",updated_at=hold["created_at"])),response([hold]),
            response(dict(state="open",updated_at="2026-02-01T00:00:00Z")),response([hold,accepted])]
        for expected in ("pending","held-citation","pending-or-edited","accepted-unreviewed"):
            self.assertEqual(feedback.check(7,opener=self.client),expected)
        for call in self.client.open.call_args_list:
            self.assertIsNone(call.args[0].get_header("Authorization"))
