"""Validate requests and load the evaluated V2 matcher on first use."""
import csv,io,re
from threading import RLock
from model_v2 import ReviewedV2Matcher
MATCH_THRESHOLD = 0.50


class InputError(ValueError):pass


def is_match(probability):
    return probability >= MATCH_THRESHOLD

def validate_text(value,kind):
    # Content sufficiency guard for the UI, independent of model features.
    n=40 if kind=='jd' else 60
    tokens=re.findall(r'\b[^\W\d_]{2,}\b',value,flags=re.UNICODE)
    if len(value.strip())<n or len(tokens)<(7 if kind=='jd' else 10) or len(set(x.lower() for x in tokens))<5:raise InputError(kind)
    if len(value)>120000:raise InputError('long')

class MatcherService:
    def __init__(self, factory=ReviewedV2Matcher):
        self.factory = factory
        self.model = None
        self.lock = RLock()

    def predict(self, resume, jd):
        validate_text(resume, 'resume')
        validate_text(jd, 'jd')
        with self.lock:
            if self.model is None:
                self.model = self.factory()
            return self.model.predict(resume, jd)

def rank(rows):
    rows=sorted(rows,key=lambda x:x['match_probability'],reverse=True);last=None;current=0
    for i,row in enumerate(rows,1):
        if last is None or last!=row['match_probability']:current=i
        row['rank']=current;last=row['match_probability']
    return rows

def csv_export(rows):
    out=io.StringIO();w=csv.writer(out);w.writerow(['Rank','Candidate','Match probability','Matching Score (%)','Prediction'])
    for r in rows:
        name=r['name'];name="'"+name if name.lstrip().startswith(('=','+','-','@')) else name
        w.writerow([r['rank'],name,r['match_probability'],100*r['match_probability'],'MATCH' if is_match(r['match_probability']) else 'NOT MATCH'])
    return out.getvalue().encode('utf-8-sig')
