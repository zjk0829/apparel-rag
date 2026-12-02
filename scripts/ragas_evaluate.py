"""对实际生成上下文进行RAGAS评测；需要安装完整依赖及配置评估模型。"""
import argparse
import json
from pathlib import Path

if __name__=='__main__':
    from datasets import Dataset
    from ragas import evaluate
    from ragas.metrics import faithfulness
    from ragas.llms import LangchainLLMWrapper
    from langchain_openai import ChatOpenAI
    from base.config import Settings
    parser=argparse.ArgumentParser();parser.add_argument('report');parser.add_argument('--output',default='runtime/ragas.csv');args=parser.parse_args()
    settings=Settings()
    report=json.loads(Path(args.report).read_text(encoding='utf-8'))
    if report['mode']!='full':
        raise SystemExit('RAGAS评测只接受完整模型生成结果，不能将演示原文摘录作为模型忠实度成绩')
    rows=[{'question':r['question'],'answer':r['answer'],'contexts':[c['text'] for c in r['citations']]} for r in report['records'] if r['status']=='answered' and r['route'] in ('knowledge','sku_and_knowledge')]
    if not rows:
        raise SystemExit('没有可评测的生成样本')
    judge=ChatOpenAI(base_url=settings.llm_base_url,api_key=settings.llm_api_key,model=settings.llm_model,temperature=0)
    result=evaluate(Dataset.from_list(rows),metrics=[faithfulness],llm=LangchainLLMWrapper(judge))
    Path(args.output).parent.mkdir(parents=True,exist_ok=True)
    result.to_pandas().to_csv(args.output,index=False)
