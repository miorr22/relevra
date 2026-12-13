"""Text-derived feature preparation; no labels used as features, no classifier fitting."""
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd

# Historical fixed alias lexicon, reused without reading target labels.
ALIASES = json.loads((Path(__file__).parent/'skill_lexicon.json').read_text(encoding='utf-8'))
PATTERNS = {k:re.compile(r'(?<![\w+#])(?:'+ '|'.join(re.escape(a) for a in v)+r')(?![\w+#])',re.I) for k,v in ALIASES.items()}
NEG = re.compile(r"\b(?:no|not|without|never|lack|lacks|lacking|cannot|unable|can't|haven't|hasn't|don't|doesn't|didn't)\b",re.I)
ASP = re.compile(r'\b(?:interested in|wish to|want to|willing to|hope to|planning to|learning|aspiring)\b',re.I)
LIMITED = re.compile(r'\b(?:basic|beginner|introductory|limited|fundamentals?|coursework only|tutorial only)\b',re.I)
ACTION = re.compile(r'\b(?:developed|built|created|implemented|managed|used|using|analyzed|analysed|designed|delivered|led|performed|taught|negotiated|maintained)\b',re.I)
FEATURES = ['jd_skill_count','jd_no_recognized_skills','resume_skill_count','mentioned_count','affirmative_count','negative_count','aspirational_count','mention_only_count','unmentioned_count','mention_coverage','affirmative_coverage','negative_coverage','aspirational_coverage','conflicting_evidence_count','conflicting_evidence_coverage','limited_count','limited_coverage']

def job_context(job):
    extra=job.get('source_requirement_fields',{}).get('skills_required','').strip()
    return job['context_text'] + ('\n'+extra if extra else '')

def fragments(text):
    # Keep technical punctuation, split clear context changes. These are heuristic clauses.
    return [x.strip() for x in re.split(r'\n+|;|(?<=[.!?])\s+(?=[A-Z])|\s+but\s+',text,flags=re.I) if x.strip()]

def resume_evidence(resume):
    records={}
    for i,unit in enumerate(fragments(resume['context_text'])):
        matches=sorted((m.start(),m.end(),skill) for skill,pattern in PATTERNS.items() for m in pattern.finditer(unit))
        for start,end,skill in matches:
            # Limit modifiers to nearby left context; negation of lists remains conservative.
            left=unit[max(0,start-110):start]
            right=unit[end:end+45]
            state='negative' if NEG.search(left) or re.match(r'\s+(?:not|none)\b',right,re.I) else 'aspirational' if ASP.search(left) else 'limited' if LIMITED.search(left[-55:]) or LIMITED.search(right[:25]) else 'affirmative' if ACTION.search(left) else 'mention_only'
            records.setdefault(skill,[]).append(dict(unit_index=i,text=unit,status=state))
    return records

def evidence(resume,job,prepared=None):
    records=resume_evidence(resume) if prepared is None else prepared
    required={k for k,p in PATTERNS.items() if p.search(job_context(job))}
    details=[dict(skill=k,spans=records.get(k,[]),states=sorted({s['status'] for s in records.get(k,[])})) for k in sorted(required)]
    count=lambda state:sum(state in d['states'] for d in details)
    n=len(required);denom=max(n,1)
    mentioned=sum(bool(d['spans']) for d in details)
    aff=count('affirmative');neg=count('negative');asp=count('aspirational');limited=count('limited')
    conflict=sum('affirmative' in d['states'] and bool({'negative','aspirational','limited'} & set(d['states'])) for d in details)
    values=[n,int(n==0),len(records),mentioned,aff,neg,asp,count('mention_only'),n-mentioned,mentioned/denom,aff/denom,neg/denom,asp/denom,conflict,conflict/denom,limited,limited/denom]
    return dict(zip(FEATURES,values)),details

def read_docs(path,key):
    with gzip.open(path,'rt',encoding='utf-8') as f:
        return {r[key]:r for r in map(json.loads,f)}

def chunk_records(text,model):
    # Slice original text by fast-tokenizer offsets: never decode partial wordpieces.
    tok=model.tokenizer
    if not getattr(tok,'is_fast',False):
        raise ValueError('A fast tokenizer with offset mappings is required')
    limit=int(model.max_seq_length)
    budget=limit-tok.num_special_tokens_to_add(pair=False)
    if budget<32:raise ValueError('Unexpected model token budget')
    encoded=tok(text,add_special_tokens=False,truncation=False,return_offsets_mapping=True,verbose=False)
    offsets=encoded['offset_mapping'];total=len(offsets)
    if not total:
        return [dict(text='',char_start=0,char_end=0,token_start=0,token_end=0,reencoded_tokens=len(tok.encode('',add_special_tokens=True,truncation=False,verbose=False))) ]
    assert all(0<=a<b<=len(text) for a,b in offsets),'Invalid tokenizer offsets'
    chunks=[];start=0;covered_until=0
    while start<total:
        end=min(total,start+budget)
        while True:
            left=offsets[start][0];right=offsets[end-1][1]
            fragment=text[left:right]
            length=len(tok.encode(fragment,add_special_tokens=True,truncation=False,verbose=False))
            if length<=limit:break
            if end-start<=1:raise ValueError('Single source token exceeds model budget when re-tokenized')
            end=max(start+1,end-max(1,length-limit))
        assert start<=covered_until,'Source token gap'
        covered_until=max(covered_until,end)
        chunks.append(dict(text=fragment,char_start=left,char_end=right,token_start=start,token_end=end,reencoded_tokens=length))
        if end==total:break
        start=max(start+1,end-min(32,budget//4))
    assert covered_until==total,'Incomplete original-token coverage'
    return chunks

def token_chunks(text,model):
    return [r['text'] for r in chunk_records(text,model)]

def semantic_features(resumes,jobs,pairs,out):
    from sentence_transformers import SentenceTransformer
    import torch
    model=SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
    embeddings={}; counts={}; audit=dict(unique_texts=0,chunks_checked=0,max_reencoded_tokens=0,chunks_over_model_limit=0,source_token_gaps=0)
    for kind,docs in [('resume',resumes),('job',jobs)]:
        # Reused descriptions share embedding computations even when job IDs differ.
        cache={}
        for index,(key,row) in enumerate(docs.items()):
            text=job_context(row) if kind=='job' else row['context_text']
            if text not in cache:
                records=chunk_records(text,model)
                chunks=[r['text'] for r in records]
                audit['unique_texts']+=1
                audit['chunks_checked']+=len(records)
                audit['max_reencoded_tokens']=max(audit['max_reencoded_tokens'],max(r['reencoded_tokens'] for r in records))
                assert all(r['reencoded_tokens']<=model.max_seq_length for r in records)
                cache[text]=model.encode(chunks,batch_size=32,normalize_embeddings=True,convert_to_numpy=True)
            embeddings[(kind,key)]=cache[text]
            counts[(kind,key)]=len(cache[text])
            if index%100==0: print(kind,index,'/',len(docs),flush=True)
    scores=[]
    for row in pairs.itertuples(index=False):
        r=embeddings[('resume',row.resume_id)]; j=embeddings[('job',row.job_id)]
        sim=r@j.T
        scores.append([float(sim.max()),float(sim.max(axis=0).mean()),float(sim.mean()),len(r),len(j)])
    table=pairs[['resume_id','job_id']].copy()
    table[['sbert_best_chunk_similarity','sbert_mean_jd_best_similarity','sbert_mean_chunk_similarity','resume_chunk_count','jd_chunk_count']]=scores
    table.to_csv(out/'semantic_features.csv',index=False)
    revision=getattr(model[0].auto_model.config,'_commit_hash',None)
    (out/'semantic_metadata.json').write_text(json.dumps(dict(model='sentence-transformers/all-MiniLM-L6-v2',revision=revision,max_seq_length=model.max_seq_length,torch_version=torch.__version__,normalized=True,all_tokens_windowed=True,chunk_method='original_text_offsets_retokenize_checked',chunk_audit=audit),indent=2))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--with-sbert',action='store_true')
    args=parser.parse_args()
    if args.with_sbert:
        # Fail BEFORE creating outputs if dependency is missing.
        import sentence_transformers
    args.out.mkdir(parents=True,exist_ok=False)
    pairs=pd.read_csv(args.data/'pairs.csv',dtype={'resume_id':str,'job_id':str})
    resumes=read_docs(args.data/'resumes.jsonl.gz','resume_id'); jobs=read_docs(args.data/'jobs.jsonl.gz','job_id')
    rows=[]
    prepared={key:resume_evidence(doc) for key,doc in resumes.items()}
    with gzip.open(args.out/'evidence_trace.jsonl.gz','wt',encoding='utf-8') as trace:
        for row in pairs.itertuples(index=False):
            features,details=evidence(resumes[row.resume_id],jobs[row.job_id],prepared[row.resume_id])
            rows.append(dict(resume_id=row.resume_id,job_id=row.job_id,**features))
            trace.write(json.dumps(dict(resume_id=row.resume_id,job_id=row.job_id,requirements=details))+'\n')
    pd.DataFrame(rows).to_csv(args.out/'evidence_features.csv',index=False)
    meta=dict(status='evidence_complete_semantics_pending',pairs=len(pairs),version='hybrid-features-1.2-chunkfix',features=FEATURES,vocabulary=ALIASES,limitations=['Historical fixed English lexicon; no full qualification/experience extraction.','Sentence-wide negation/aspiration is conservative and can misattribute context.','Zero coverage with no recognized JD skills means unknown, not no requirements.','No semantic inference of unmentioned skills in these evidence features.'],lexicon_sha256=hashlib.sha256((Path(__file__).parent/'skill_lexicon.json').read_bytes()).hexdigest(),source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in args.data.glob('*') if p.is_file()})
    if args.with_sbert:
        semantic_features(resumes,jobs,pairs,args.out)
        meta['status']='evidence_and_semantic_complete'
    (args.out/'feature_metadata.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    print('DONE:',args.out,meta['status'])

if __name__=='__main__': main()
