"""CSV治理：字段映射、去重、尺码归一、单位cm；未知单位直接报错。"""
import argparse
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd

def centimeters(value):
    match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(cm|厘米|mm|毫米)?\s*',str(value))
    if not match:
        raise ValueError('无法解析尺寸: '+str(value))
    result=float(match[1]) / (10 if match[2] in ('mm','毫米') else 1)
    if not np.isfinite(result) or result<=0:
        raise ValueError('尺寸必须为正数')
    return result

def govern(path):
    df=pd.read_csv(path,dtype=str).rename(columns={'款号':'product_code','SKU':'sku_id','品牌':'brand','尺码':'size','颜色':'color','面料':'material','衣长':'length_cm','胸围':'chest_cm','版本':'version'})
    required=['product_code','sku_id','brand','size','color','material','length_cm','chest_cm','version']
    if set(required)-set(df.columns):
        raise ValueError('缺少必填列: '+str(set(required)-set(df.columns)))
    df=df[required].apply(lambda col:col.str.strip())
    if df.isna().any().any() or (df=='').any().any():
        raise ValueError('存在空字段，请先核对商品源数据')
    for col in ['product_code','size']:
        df[col]=df[col].str.upper()
    for col in ['length_cm','chest_cm']:
        df[col]=df[col].map(centimeters)
    df=df.drop_duplicates()
    if df.duplicated(['brand','sku_id']).any():
        raise ValueError('同一SKU存在冲突版本或参数，需人工裁定')
    return df.to_dict(orient='records')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('csv');parser.add_argument('output');args=parser.parse_args()
    Path(args.output).write_text(json.dumps(govern(args.csv),ensure_ascii=False,indent=2),encoding='utf-8')
