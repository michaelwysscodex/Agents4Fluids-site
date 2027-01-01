import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from scientific import check, crossref


def example(name="example.json"):
    item = json.loads(Path(__file__).with_name(name).read_text())
    paper = item["paper"]
    paper.update(doi="10.1234/Test", title="Heat capacity of H₂O", authors="A. Smith")
    paper["dataset"]["source_url"] = "https://doi.org/10.1234/test"
    return item


class Scientific(unittest.TestCase):
    def setUp(self):
        self.item = example()
        self.paper = self.item["paper"]
        self.metadata = {"DOI": "10.1234/test", "title": ["Heat capacity of H<sub>2</sub>O."],
                         "published-online": {"date-parts": [[2020, 12]]},
                         "issued": {"date-parts": [[2021]]}, "author": [{"family": "Smith"}]}
        self.lookup = Mock(return_value=self.metadata)

    def test_article_and_thresholds(self):
        self.assertIsNone(check(self.item, lookup=self.lookup))
        self.lookup.assert_called_once_with("10.1234/Test")
        self.assertIsNone(check(example("example-series.json"), lookup=self.lookup))

    def test_registry_mismatch_and_failure(self):
        for field, bad in [("title", "Different paper"), ("year", 2010), ("authors", "Other")]:
            paper = dict(self.paper, **{field: bad})
            self.assertEqual(check(dict(self.item, paper=paper), lookup=self.lookup), "citation")
        self.lookup.return_value = dict(self.metadata, DOI="10.1234/wrong")
        self.assertEqual(check(self.item, lookup=self.lookup), "doi")
        self.lookup.side_effect = HTTPError("https://api.crossref.org", 404, "missing", {}, None)
        self.assertEqual(check(self.item, lookup=self.lookup), "doi")
        self.lookup.side_effect = TimeoutError("registry unavailable")
        self.assertEqual(check(self.item, lookup=self.lookup), "registry")

    def test_registry_url(self):
        with patch("scientific.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps({"message": self.metadata}).encode()
            self.assertEqual(crossref("10.1234/a/b"), self.metadata)
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.crossref.org/works/10.1234%2Fa%2Fb")

    def test_unsafe_values_never_reach_registry(self):
        for field, bad in [("id", "../path"), ("id", "abc\n"), ("id", "con"),
                           ("authors", "person@example.com"), ("title", "<b>unsafe</b>")]:
            paper = dict(self.paper, **{field: bad})
            self.assertEqual(check(dict(self.item, paper=paper), lookup=self.lookup), "metadata")
        for url in ["https://example.org/?token=demo", "https://doi.org/10.1234/other", "file:///etc"]:
            self.paper["dataset"]["source_url"] = url
            self.assertEqual(check(self.item, lookup=self.lookup), "metadata")
        self.paper["doi"] = "10.1234/../../foo"
        self.assertEqual(check(self.item, lookup=self.lookup), "doi")
        self.lookup.assert_not_called()

    def test_holds(self):
        row = self.paper["observations"][0]
        for field, bad, result in [("value", 1e100, "magnitude"),
                                   ("temperature_K", -12, "temperature"),
                                   ("locator", "unknown", "locator"),
                                   ("original_value", "1e2", "conversion")]:
            self.paper["observations"][0] = dict(row, **{field: bad})
            self.assertEqual(check(self.item, lookup=self.lookup), result)
        self.paper["observations"].pop()
        self.assertEqual(check(self.item, lookup=self.lookup), "coverage")
        self.lookup.assert_not_called()

    def test_duplicate_and_replicate(self):
        rows = self.paper["observations"]
        rows[1] = dict(rows[0], id="sample2")
        self.assertEqual(check(self.item, lookup=self.lookup), "duplicate-point")
        rows[1]["replicate"] = "2"
        self.assertIsNone(check(self.item, lookup=self.lookup))

    def test_composition(self):
        parts = self.paper["dataset"]["conditions"][0]["components"]
        parts.append(dict(parts[0], name="trace", amount="4.5"))
        self.assertEqual(check(self.item, lookup=self.lookup), "composition")
        parts[0]["amount"] = "95.5"
        self.assertIsNone(check(self.item, lookup=self.lookup))
