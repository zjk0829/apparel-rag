import re
import unicodedata
import jieba
import logging
jieba.setLogLevel(logging.ERROR)
for word in ('机洗', '水洗', '干洗', '衣长', '胸围', '退货', '换货', '洗护', '面料'):
    jieba.add_word(word, freq=100000)

def normalize(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text)).lower().strip('？?。.!！')

def tokens(text):
    # 保留否定词、数字和款号；中英文统一大小写。
    return [t for t in jieba.lcut(normalize(text)) if re.search(r'[\w\u4e00-\u9fff]', t)]
