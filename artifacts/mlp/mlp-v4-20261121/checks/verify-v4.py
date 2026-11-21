import csv, hashlib, json, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import joblib
sys.path.insert(0, '/home/ubuntu/ddos-lab')
from mlp_common import events, FEATURES
root = Path('/home/ubuntu/ddos-lab')
data = root/'results/mlp-v4-20261121'
models = root/'results/models-v4-20261121'
manifest = json.loads((data/'manifest.json').read_text())
assert not manifest['preview_only'] and len(manifest['episodes']) == 60
assert all(p['duration'] == 16 for p in manifest['episodes'])
assert json.loads((data/'feature-schema.json').read_text())['features'] == FEATURES
spec=json.loads((data/'run-spec.json').read_text())
for name,digest in spec['source_sha256'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
for name, digest in manifest['source_sha256'].items():
    assert hashlib.sha256((root/name).read_bytes()).hexdigest() == digest
rows = list(csv.DictReader((data/'features.csv').open()))
def key(r): return (r['episode'],r['protocol'],r['ip'],r['window_end'])
by_key = {key(r):r for r in rows}
assert len(by_key) == len(rows)
features_hash = hashlib.sha256((data/'features.csv').read_bytes()).hexdigest()
predictions = list(csv.DictReader((models/'predictions.csv').open()))
all_metrics = json.loads((models/'evaluation.json').read_text())
verified = []
errors = {}
for folder in sorted(models.glob('*-train-*')):
    config = json.loads((folder/'config.json').read_text())
    protocol, regime = config['protocol'], config['training_regime']
    assert config['dataset_sha256'] == features_hash and config['threshold'] == .5
    selected = json.loads((folder/'training-row-ids.json').read_text())
    for s in selected:
        assert by_key[(s['episode'],protocol,s['ip'],str(s['window_end']))]['split'] == 'train'
    pred = [r for r in predictions if r['protocol'] == protocol and r['training_regime'] == regime]
    test = [by_key[key(r)] for r in pred]
    assert all(r['split'] == 'test' for r in test)
    assert {key(r) for r in test} == {key(r) for r in rows if r['split']=='test' and r['protocol']==protocol}
    assert all(r['label'] == t['label'] for r,t in zip(pred,test))
    x = np.array([[float(r[f]) if r[f] else np.nan for f in config['features']] for r in test])
    fitted = joblib.load(folder/'model.joblib').predict_proba(x)[:,1]
    saved = np.array([float(r['risk']) for r in pred])
    np.testing.assert_allclose(fitted,saved,atol=1e-12,rtol=1e-12)
    with np.load(folder/'weights.npz') as w:
        z = (np.log1p(np.where(np.isnan(x),w['impute'],x))-w['mean'])/w['scale']
        for layer in (0,1): z = np.maximum(0,z@w[f'W{layer}']+w[f'b{layer}'])
        score = (z@w['W2']+w['b2']).ravel()
        portable = 1/(1+np.exp(-score))
    np.testing.assert_allclose(portable,saved,atol=1e-12,rtol=1e-12)
    assert np.array_equal(saved >= .5,[int(r['prediction']) for r in pred])
    for level in ('all','1','2','3'):
        subset=[r for r in pred if level=='all' or r['difficulty']==level]
        c=Counter((int(r['label']),int(r['prediction'])) for r in subset)
        metric=next(m for m in all_metrics if m['protocol']==protocol and m['training_regime']==regime and m['test_difficulty']==level)
        assert metric['confusion_matrix']==[[c[0,0],c[0,1]],[c[1,0],c[1,1]]]
        assert abs(metric['attack_recall']-c[1,1]/(c[1,0]+c[1,1]))<1e-12
        assert abs(metric['normal_false_positive_rate']-c[0,1]/(c[0,0]+c[0,1]))<1e-12
    verified.append({'model':folder.name,'test_predictions':len(pred),'portable_max_error':float(np.max(abs(portable-saved)))})
    if regime=='mixed_full':
        groups=defaultdict(list)
        for p,t in zip(pred,test): groups[('true_' if p['prediction']==p['label'] else 'false_')+('positive' if p['prediction']=='1' else 'negative')].append(t)
        errors[protocol]={g:{'windows':len(rs),'feature_medians':{f:float(np.nanmedian([float(r[f]) for r in rs])) if any(np.isfinite(float(r[f])) for r in rs) else None for f in config['features']}} for g,rs in groups.items()}
counts = Counter()
for folder in sorted((data/'episodes').iterdir()):
    plan=json.loads((folder/'plan.json').read_text())
    for role in ('normal','attack'):
        runtime=json.loads((folder/f'plan-{role}.json').read_text())
        assert set(runtime)=={'start','duration','start_barrier','actors'}
        assert runtime['actors']==[a for a in plan['actors'] if a['role']==role]
    for role,names in {'attack':['attack-sent.jsonl'],'normal':['normal-access.jsonl','normal-dns.jsonl']}.items():
        logs=[json.loads(line) for name in names for line in (folder/name).read_text().splitlines()]
        expected=Counter()
        observed=Counter(r['protocol'] for r in logs)
        for a in plan['actors']:
            if a['role']==role: expected[a['protocol']]+=len(events(a,plan['duration']))
        assert expected==observed,(folder.name,role,expected,observed)
        for r in logs:
            prefix=role+'/'+r['protocol']
            counts[prefix+'/planned']+=1
            counts[prefix+'/deadline_missed']+=r.get('error')=='generator_deadline_missed'
            counts[prefix+'/generator_skipped']+=(r.get('error') or '').startswith('generator_')
checks={'models':verified,'feature_sha256':features_hash,'source_hashes_unchanged':True,'training_rows_train_only':True,'prediction_rows_complete_test_only':True,'saved_predictions_match_reloaded_models':True,'portable_weights_match_predictions':True,'confusion_counts_and_primary_rates_recomputed':True,'generator_event_logs_match_seeded_schedules':True,'generator_counts':dict(counts),'notes':['No data, predictions, thresholds or weights were changed during verification.','Feature medians describe error groups; they do not establish causal feature importance.']}
(models/'verification.json').write_text(json.dumps(checks,indent=2)+'\n')
(models/'error-analysis.json').write_text(json.dumps(errors,indent=2)+'\n')
print(json.dumps({'verified_models':len(verified),'rows':len(rows),'generator_counts':dict(counts),'error_groups':errors},indent=2))
