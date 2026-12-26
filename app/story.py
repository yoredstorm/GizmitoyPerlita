"""Source-preserving sequential story segmentation.

Narration offsets are measured in Python Unicode character indexes against the
stored source, not the model's paraphrase. No non-whitespace source character is
discarded, and entire paragraphs are not treated as mandatory single turns.
"""
import re
from dataclasses import dataclass

MAX_FRAGMENT = 490
MIN_PREFERRED = 170

@dataclass(frozen=True)
class Fragment:
    start: int
    end: int
    text: str

def split_story(source: str) -> list[Fragment]:
    parts=[]
    start=0
    n=len(source)
    while start<n:
        while start<n and source[start].isspace():
            start+=1
        if start>=n:break
        limit=min(n,start+MAX_FRAGMENT)
        if limit==n:
            end=n
        else:
            window=source[start:limit+1]
            # Prefer sentence or paragraph boundaries; close Spanish quotes.
            sentences=[start+m.end() for m in re.finditer(r'[.!?…]+[»”"\')\]]*(?=\s)|\n\s*\n',window)
                       if start+m.end()<=limit]
            useful=[i for i in sentences if i-start>=MIN_PREFERRED]
            if useful:
                end=useful[-1]
            elif sentences and sentences[-1]-start>=55:
                end=sentences[-1]
            else:
                clauses=[start+m.end() for m in re.finditer(r'[,;:]+(?=\s)',window)
                         if start+m.end()<=limit and m.end()>=MIN_PREFERRED]
                spaces=[start+m.start() for m in re.finditer(r'\s+',window)
                        if start+m.start()<=limit and m.start()>0]
                end=clauses[-1] if clauses else (spaces[-1] if spaces else limit)
        trimmed=end
        while trimmed>start and source[trimmed-1].isspace():trimmed-=1
        if trimmed<=start:trimmed=end
        parts.append(Fragment(start,trimmed,source[start:trimmed]))
        start=end
    return parts
