"""按标题/条款解析，父子块保留来源及表头；扫描PDF明确拒绝静默入库。"""
import hashlib
import re
from pathlib import Path

def stable_id(*parts):
    return hashlib.sha256('|'.join(map(str, parts)).encode()).hexdigest()[:32]

def read_sections(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in ('.md', '.txt'):
        text = path.read_text(encoding='utf-8')
    elif suffix == '.pdf':
        from pypdf import PdfReader
        pages = [p.extract_text(extraction_mode='layout') or '' for p in PdfReader(path).pages]
        if any(len(p.strip()) < 10 for p in pages):
            raise ValueError('PDF含扫描或空白页，需先人工检查/OCR；本项目未接入OCR')
        text = '\n\n'.join(f'# 第{i+1}页\n{p}' for i, p in enumerate(pages))
    elif suffix == '.docx':
        from docx import Document
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        doc = Document(path)
        parts = []
        # 保留段落与表格的原始顺序，表格每行带表头。
        for item in doc.iter_inner_content():
            if isinstance(item, Paragraph):
                parts.append(('# ' if item.style.name.startswith('Heading') else '') + item.text)
            elif isinstance(item, Table):
                rows = [[c.text for c in r.cells] for r in item.rows]
                for row in rows[1:]:
                    parts.append('；'.join(f'{h}: {v}' for h, v in zip(rows[0], row)))
        text = '\n'.join(parts)
    else:
        raise ValueError('仅支持MD、TXT、可提取文本PDF、DOCX')
    # Markdown规格表每行复制表头，避免切分后丢失单位。
    lines, header = [], None
    for line in text.splitlines():
        if line.strip().startswith('|'):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if all(re.fullmatch(r'[: -]+', c) for c in cells):
                continue
            if header is None:
                header = cells
            else:
                lines.append('；'.join(f'{h}: {v}' for h, v in zip(header, cells)))
        else:
            header = None
            lines.append(line)
    sections = re.split(r'(?m)(?=^#{1,6} |^第[一二三四五六七八九十0-9]+[章节条])', '\n'.join(lines))
    return [s.strip() for s in sections if s.strip()]

class Chunker:
    def __init__(self, tokenizer=None, parent_size=1200, child_size=300, overlap=50):
        if not 0 <= overlap < child_size <= parent_size:
            raise ValueError('切分参数需满足0 <= overlap < child <= parent')
        self.tokenizer, self.parent_size, self.child_size, self.overlap = tokenizer, parent_size, child_size, overlap
    def encode(self, text):
        return self.tokenizer.encode(text, add_special_tokens=False) if self.tokenizer else list(text)
    def decode(self, ids):
        return self.tokenizer.decode(ids) if self.tokenizer else ''.join(ids)
    def split(self, path, meta):
        parents, children = [], []
        for section_index, section in enumerate(read_sections(path)):
            ids = self.encode(section)
            for offset in range(0, len(ids), self.parent_size):
                part = ids[offset:offset+self.parent_size]
                parent_id = stable_id(meta['doc_id'], meta['version'], section_index, offset)
                parent = {**meta, 'id': parent_id, 'source': Path(path).name,
                          'text': self.decode(part), 'section': section_index,
                          'length_unit': 'token' if self.tokenizer else 'character'}
                parents.append(parent)
                for start in range(0, len(part), self.child_size-self.overlap):
                    children.append({**meta, 'id': stable_id(parent_id, start), 'parent_id': parent_id,
                                     'text': self.decode(part[start:start+self.child_size])})
                    if start+self.child_size >= len(part):
                        break
        return parents, children
