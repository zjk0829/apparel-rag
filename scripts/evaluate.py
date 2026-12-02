"""只报告本次样本实测，不写入简历历史成绩。"""
import json
import argparse
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from base.config import ROOT, Settings
from base.schemas import QueryRequest
from app import build_service

def evaluate(service, cases):
    records=[]
    for i,case in enumerate(cases):
        result=service.query(QueryRequest(query=case['question'],session_id=f'eval-session-{i}'))
        relevant=set(case.get('relevant_child_ids',[]))
        retrieved=set(result.trace.get('child_ids',[])[:5])
        records.append({'question':case['question'],'route_correct':result.route==case['expected_route'],
                        'status_correct':result.status==case['expected_status'],
                        'recall_at_5':len(relevant&retrieved)/len(relevant) if relevant else None,
                        **result.model_dump()})
    recalls=[r['recall_at_5'] for r in records if r['recall_at_5'] is not None]
    return {'created_at':datetime.now(timezone.utc).isoformat(),'mode':service.settings.app_mode,
            'sample_count':len(records),'retrieval_sample_count':len(recalls),
            'route_accuracy':float(np.mean([r['route_correct'] for r in records])),
            'status_accuracy':float(np.mean([r['status_correct'] for r in records])),
            'recall_at_5':float(np.mean(recalls)) if recalls else None,
            'recall_stage':'最终子块列表，父块去重前；demo为BM25，full为RRF与精排后',
            'p95_ms':float(np.percentile([r['elapsed_ms'] for r in records],95)),
            'faq_hit_rate':sum(r['route']=='faq' and r['status']=='answered' for r in records)/len(records),
            'faithfulness':None,'note':'小型演示回归集，串行调用服务层耗时，不代表生产API P95；未调用RAGAS，不报告忠实度。',
            'records':records}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cases',default=str(ROOT/'data/eval_cases.json'));parser.add_argument('--output',default=str(ROOT/'docs/demo-evaluation.json'));args=parser.parse_args()
    service=build_service(Settings())
    report=evaluate(service,json.loads(Path(args.cases).read_text(encoding='utf-8')))
    Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='records'},ensure_ascii=False,indent=2))
