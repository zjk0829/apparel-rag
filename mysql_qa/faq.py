import re
from difflib import SequenceMatcher
from rank_bm25 import BM25Okapi
from rag_qa.core.text import normalize, tokens

class FAQSearch:
    def __init__(self, store, cache, ttl):
        self.store, self.cache, self.ttl = store, cache, ttl

    def search(self, query, brand, channel):
        rows = self.store.faq_rows(brand, channel)
        if not rows:
            return None
        questions = [(row, question) for row in rows for question in [row['question']] + row.get('aliases', [])]
        normalized = normalize(query)
        matched = next((r for r, q in questions if normalize(q) == normalized), None)
        method = 'exact'
        if matched is None:
            # 拒绝商品问题、复合问题及否定条件的模糊FAQ捷径。
            if re.search(r'[A-Za-z]\d{3}|不|没|未|而且|以及|同时|面料|衣长|机洗', query):
                return None
            scores = BM25Okapi([tokens(q) for _, q in questions]).get_scores(tokens(query))
            best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[0]
            candidate, question = questions[best]
            similarity = SequenceMatcher(None, normalized, normalize(question)).ratio()
            if scores[best] <= 0 or similarity < .88:
                return None
            matched, method = candidate, 'bm25'
        key = f"faq:{brand}:{channel}:{matched['id']}:{matched['version']}"
        cached = self.cache.get(key)
        if cached != matched:
            cached = matched
            self.cache.put(key, cached, self.ttl)
        return {**cached, 'match_method': method}
