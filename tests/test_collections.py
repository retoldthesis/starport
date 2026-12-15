import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from starport import core

PAGE = '''
<div data-panel="{&quot;type&quot;:&quot;PanelGroup&quot;}" id="sharedfile_111" class="collectionItem"><a>x</a></div>
<div data-panel="{}" id="sharedfile_222" class="collectionItem"></div>
<div class="collectionItem" id="sharedfile_333"></div>
<div id="sharedfile_111" class="collectionItem"></div>
<div id="sharedfile_999" class="somethingElse"></div>
'''

class T(unittest.TestCase):
    def test_parse_order_and_dedupe(self):
        self.assertEqual(core.parse_collection_page(PAGE), ["111", "222", "333"])
    def test_empty(self):
        self.assertEqual(core.parse_collection_page("<html></html>"), [])
    def test_api_refusal_falls_back_to_page(self):
        orig_post, orig_page = core._post, core._collection_page_items
        core._post = lambda *a, **k: {"collectiondetails": [{"result": 9}]}
        core._collection_page_items = lambda cid: ["5", "6"]
        try: self.assertEqual(core.collection_items("1"), ["5", "6"])
        finally: core._post, core._collection_page_items = orig_post, orig_page
    def test_api_ok_is_used(self):
        orig_post = core._post
        core._post = lambda *a, **k: {"collectiondetails": [{"result": 1, "children": [
            {"publishedfileid": "7", "filetype": 0}, {"publishedfileid": "8", "filetype": 2}]}]}
        try: self.assertEqual(core.collection_items("1"), ["7"])
        finally: core._post = orig_post
    def test_network_errors_give_empty(self):
        orig_post, orig_page = core._post, core._collection_page_items
        def boom(*a, **k): raise OSError("down")
        core._post = boom; core._collection_page_items = boom
        try: self.assertEqual(core.collection_items("1"), [])
        finally: core._post, core._collection_page_items = orig_post, orig_page

    def test_rate_limit_is_reported(self):
        import urllib.error
        orig_post, orig_page = core._post, core._collection_page_items
        def limited(cid): raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        core._post = lambda *a, **k: {"collectiondetails": [{"result": 9}]}
        core._collection_page_items = limited
        try:
            with self.assertRaises(RuntimeError) as c: core.collection_items("1")
            self.assertIn("limiting", str(c.exception))
        finally: core._post, core._collection_page_items = orig_post, orig_page
    def test_resolve_empty_raises(self):
        o = (core.collection_items, core.item_details)
        core.collection_items = lambda c: []; core.item_details = lambda ids: {}
        try:
            with self.assertRaises(RuntimeError): core.resolve_workshop("123")
        finally: core.collection_items, core.item_details = o
    def test_resolve_collection(self):
        o = (core.collection_items, core.item_details)
        core.collection_items = lambda c: ["5", "6"]
        core.item_details = lambda ids: {"5": {"title": "A", "time_updated": 3}, "6": {"title": "B"}}
        try: self.assertEqual(core.resolve_workshop("https://x/?id=9"), [{"id": "5", "title": "A", "updated": 3}, {"id": "6", "title": "B", "updated": 0}])
        finally: core.collection_items, core.item_details = o

if __name__ == "__main__": unittest.main()
