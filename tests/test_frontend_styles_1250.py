"""Every class created at runtime must be styled in the served stylesheet."""
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/"app"/"static"
# Query hooks only: they always accompany a styled .button class.
HOOKS={"profile-preview-button","behavior-preview-button"}
STRING=re.compile(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'')
CLASS=re.compile(r"^[a-z][a-z0-9-]*$")

def call_args(source,name):
    """Top-level argument source for each name(...) call, ignoring quoted text."""
    for match in re.finditer(r"(?<![\w.$])"+name+r"\(",source):
        depth=0;quote=None;args=[];start=i=match.end()
        while i<len(source):
            c=source[i]
            if quote:
                if c=="\\":i+=1
                elif c==quote:quote=None
            elif c in "\"'`":quote=c
            elif c in "([{":depth+=1
            elif c in ")]}":
                if not depth:break
                depth-=1
            elif c=="," and not depth:args.append(source[start:i]);start=i+1
            i+=1
        args.append(source[start:i])
        yield args

def literals(expression):
    # Comparisons such as speaker==="perlita" are conditions, not classes.
    expression=re.sub(r'[!=]==?\s*"[^"]*"',"",expression)
    return {token for m in STRING.finditer(expression) for token in (m.group(1) or m.group(2) or "").split() if CLASS.match(token)}

def runtime_classes():
    found=set()
    for path in STATIC.glob("*.js"):
        source=path.read_text(encoding="utf-8")
        for name,position in (("el",2),("node",2),("button",1)):
            for args in call_args(source,name):
                if len(args)>position:found|=literals(args[position])
        for expression in re.findall(r"\.className\s*=\s*([^;]+);",source):found|=literals(expression)
        for expression in re.findall(r"classList\.(?:add|toggle)\(([^,)]+)",source):found|=literals(expression)
    return found-HOOKS

class Classes(HTMLParser):
    def __init__(self):super().__init__();self.found=set()
    def handle_starttag(self,tag,attrs):self.found|=set((dict(attrs).get("class") or "").split())

class FrontendStyles1250(unittest.TestCase):
    def setUp(self):
        sheets=list((STATIC/"ui").glob("*.css"));self.assertTrue(sheets,"Falta el build: npm run build en web/")
        self.css="\n".join(p.read_text(encoding="utf-8") for p in sheets)
        self.page=(STATIC/"index.html").read_text(encoding="utf-8")
    def missing(self,classes):
        return sorted(c for c in classes if not re.search(r"\."+re.escape(c)+r"(?![\w-])",self.css))
    def test_runtime_classes_are_styled(self):
        classes=runtime_classes()
        self.assertGreater(len(classes),90)
        self.assertEqual(self.missing(classes),[])
    def test_page_classes_are_styled(self):
        parser=Classes();parser.feed(self.page)
        self.assertEqual(self.missing(parser.found),[])
    def test_no_remote_fonts_and_one_version(self):
        from app.main import app
        self.assertNotIn("fonts.googleapis",self.page+self.css)
        self.assertEqual(json.loads((ROOT/"web"/"package.json").read_text(encoding="utf-8"))["version"],app.version)
        self.assertIn(f"app.js?v={app.version}",self.page)
        self.assertIn(f"Versión {app.version}",self.page)
        imports=set(re.findall(r'from "\./(?!persona-controls)[\w-]+\.js\?v=([\d.]+)"',(STATIC/"app.js").read_text(encoding="utf-8")))
        self.assertEqual(imports,{app.version})

if __name__=="__main__":unittest.main()
