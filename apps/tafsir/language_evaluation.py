"""Measure the deployed language gate against labelled examples without writing translations."""
import json
from collections import Counter, defaultdict
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
from . import language_gate as gate
from verification.errors import InvalidInput


def load_examples(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    ids, families = set(), {}
    for row in rows:
        for field in ('id','family','split','category','target','source','translation','actual_language','expected','label_status','origin'):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f'Missing/invalid {field} in dataset row: {row.get("id")}')
        if row['id'] in ids or row['split'] not in ('calibration','holdout') or row['expected'] not in ('accept','reject','review') or row['target'] not in gate.SUPPORTED:
            raise ValueError(f'Invalid or duplicate dataset row: {row["id"]}')
        if families.setdefault(row['family'], row['split']) != row['split']:
            raise ValueError(f'Family crosses evaluation splits: {row["family"]}')
        ids.add(row['id'])
    if not rows:
        raise ValueError('Empty dataset')
    return rows


def evaluate_case(row, scorer=gate.score_languages):
    ranked = []
    calls = []
    def capture(text):
        current = sorted(scorer(text), key=lambda pair: pair[1], reverse=True)
        if not calls:
            ranked.extend(current)
        calls.append({'top_candidates': [{'language': lang, 'score': score} for lang,score in current[:5]]})
        return current
    try:
        gate.assess_language(row['source'], row['translation'], row['target'], scorer=capture)
        decision, reason = 'accept', 'passed'
    except InvalidInput as exc:
        # An absent/broken detector is an infrastructure failure, not a successful rejection.
        if 'requirements-language' in str(exc) or not str(exc).startswith('Language gate:'):
            raise
        decision, reason = 'block', str(exc)
    expected_accept = row['expected'] == 'accept'
    actual_accept = decision == 'accept'
    outcome = ('TP' if expected_accept else 'FP') if actual_accept else ('FN' if expected_accept else 'TN')
    return dict(row, decision=decision, reason=reason, outcome=outcome,
                threshold_eligible=decision=='accept' or reason.startswith('Language gate: expected '),
                classifier_calls=calls,
                detected=ranked[0][0] if ranked else None,
                score=ranked[0][1] if ranked else None,
                margin=ranked[0][1]-(ranked[1][1] if len(ranked)>1 else 0) if ranked else None,
                top_candidates=[{'language': lang, 'score': score} for lang,score in ranked[:5]])


def metrics(results):
    c=Counter(r['outcome'] for r in results)
    tp, tn, fp, fn=(c[k] for k in ('TP','TN','FP','FN'))
    def ratio(a,b): return a/b if b else None
    return dict(n=len(results), TP=tp,TN=tn,FP=fp,FN=fn,
                accuracy=ratio(tp+tn,len(results)), false_accept_rate=ratio(fp,fp+tn),
                false_reject_rate=ratio(fn,fn+tp))


def grouped_metrics(results, key):
    groups=defaultdict(list)
    for r in results: groups[r[key]].append(r)
    return {k:metrics(v) for k,v in sorted(groups.items())}


def calibration_grid(results):
    """Re-score only calibration rows, keeping the echo/minimum-prose rules fixed."""
    if any(r['split']!='calibration' for r in results):
        raise ValueError('Threshold exploration is restricted to calibration data.')
    out=[]
    for score in (.55,.60,.65,.70,.75,.80,.85,.90,.95):
        for margin in (.10,.15,.20,.25,.30):
            revised=[]
            for r in results:
                accept = r.get('threshold_eligible', False) and r['detected']==r['target'] and r['score'] is not None and r['score']>=score and r['margin']>=margin
                expected=r['expected']=='accept'
                outcome=('TP' if expected else 'FP') if accept else ('FN' if expected else 'TN')
                revised.append(dict(r,outcome=outcome))
            out.append(dict(min_score=score,min_margin=margin,**metrics(revised)))
    return out


def report(rows, scorer=gate.score_languages, sweep=False):
    results=[evaluate_case(row,scorer) for row in rows]
    try: detector_version=version('lingua-language-detector')
    except PackageNotFoundError: detector_version=None
    payload=dict(policy={'name':gate.POLICY,'copy_min_words':gate.COPY_MIN_WORDS,'copy_min_letters':gate.COPY_MIN_LETTERS,'local_min_letters':gate.LOCAL_MIN_LETTERS,'local_min_score':gate.LOCAL_MIN_SCORE,'local_min_margin':gate.LOCAL_MIN_MARGIN,'min_letters':gate.MIN_LETTERS,'min_score':gate.MIN_SCORE,'min_margin':gate.MIN_MARGIN,'detector_version':detector_version},
                 overall=metrics(results),by_target=grouped_metrics(results,'target'),by_category=grouped_metrics(results,'category'),by_split=grouped_metrics(results,'split'),cases=results)
    if sweep: payload['calibration_grid']=calibration_grid(results)
    return payload
