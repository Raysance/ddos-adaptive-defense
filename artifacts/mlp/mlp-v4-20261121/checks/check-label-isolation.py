from pathlib import Path
import csv,json,math,shutil,sys,tempfile
sys.path.insert(0,'/home/ubuntu/ddos-lab')
from extract_mlp_features import extract_episode
from mlp_common import FEATURES
root=Path('/home/ubuntu/ddos-lab/results/mlp-v4-20261121')
source=root/'episodes/mixed-switching-d2-r00'
with tempfile.TemporaryDirectory(prefix='d9-label-check-') as tmp:
    p=Path(tmp)
    for name in ('plan.json','http-ingress.jsonl','attack-sent.jsonl','traffic.pcap'):
        shutil.copyfile(source/name,p/name)
    original,_=extract_episode(p)
    plan=json.loads((p/'plan.json').read_text())
    for actor in plan['actors']: actor['role']='normal'
    (p/'plan.json').write_text(json.dumps(plan))
    (p/'attack-sent.jsonl').write_text('')
    changed,_=extract_episode(p)
    assert len(original)==len(changed)
    counts={proto:{'windows':0,'changed_labels':0,'changed_inputs':0} for proto in FEATURES}
    for a,b in zip(original,changed):
        assert (a['protocol'],a['ip'],a['window_end'])==(b['protocol'],b['ip'],b['window_end'])
        count=counts[a['protocol']];count['windows']+=1;count['changed_labels']+=a['label']!=b['label']
        for f in FEATURES[a['protocol']]:
            same=a[f]==b[f] or (math.isnan(a[f]) and math.isnan(b[f]))
            count['changed_inputs']+=not same
    assert all(c['changed_inputs']==0 and c['changed_labels']>0 for c in counts.values())
    result={'source_episode':source.name,'check':'Same real packets and ingress log, all roles relabeled normal and attack truth log removed; compare every MLP feature','protocols':counts,'original_dataset_unchanged':True}
    (root/'feature-label-isolation-check.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
