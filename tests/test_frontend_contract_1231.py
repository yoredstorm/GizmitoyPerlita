import re
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

class IDs(HTMLParser):
    def __init__(self):super().__init__();self.ids=[];self.panes=[];self.tabs=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if "id" in a:self.ids.append(a["id"])
        if "data-studio-panel" in a:self.panes.append(a["data-studio-panel"])
        if "data-studio-tab" in a:self.tabs.append(a["data-studio-tab"])

class Frontend1231(unittest.TestCase):
    def test_static_ids_and_workspace_contract(self):
        root=Path(__file__).resolve().parents[1]/"app"/"static"
        parser=IDs();parser.feed((root/"index.html").read_text(encoding="utf-8"))
        self.assertTrue(all(n==1 for n in Counter(parser.ids).values()))
        self.assertEqual(parser.panes,["prepare","live","audio","review"])
        self.assertEqual(parser.tabs,["prepare","live","review"])
        self.assertIn("tab-audio",parser.ids)
        self.assertIn("view-engine",parser.ids)
        self.assertIn("nav-more",parser.ids)
        for id in ("nav-review-count","chat-review-count","review-filter-count","moderation-alert-status"):
            self.assertIn(id,parser.ids)
        js="\n".join((root/name).read_text(encoding="utf-8") for name in ("app.js","studio-navigation.js","technical-panel.js"))
        self.assertFalse(set(re.findall(r'\$\("([^"]+)"\)',js))-set(parser.ids))
        self.assertIn("audience-memory-mode",parser.ids)
        self.assertIn("audience-mode",parser.ids)
        for id in ("audio-player","audio-monitor","server-player","promotion-fields","plan-content","profiles","episode-delivery"):
            self.assertIn(id,parser.ids)
