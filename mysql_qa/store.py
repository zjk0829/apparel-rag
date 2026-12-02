"""SQLAlchemy统一支持演示SQLite和完整部署MySQL。所有查询使用绑定参数。"""
import json
from datetime import date
from pathlib import Path
from sqlalchemy import create_engine, MetaData, Table, Column, String, Text, Boolean, select, update, delete
from base.config import ROOT

metadata = MetaData()
products = Table('products', metadata,
    Column('sku_id', String(80), primary_key=True), Column('brand', String(32), primary_key=True),
    Column('product_code', String(32), index=True), Column('payload', Text, nullable=False))
faqs = Table('faqs', metadata,
    Column('id', String(80), primary_key=True), Column('brand', String(32)),
    Column('channel', String(32)), Column('payload', Text, nullable=False))
parents = Table('parents', metadata,
    Column('id', String(100), primary_key=True), Column('doc_id', String(80), index=True),
    Column('version', String(40)), Column('active', Boolean, default=False), Column('payload', Text, nullable=False))

def dumps(obj):
    return json.dumps(obj, ensure_ascii=False)

class Store:
    def __init__(self, url):
        if url.startswith('sqlite:///') and url != 'sqlite:///:memory:':
            path = Path(url.removeprefix('sqlite:///'))
            if not path.is_absolute():
                path = ROOT / path
            path.parent.mkdir(parents=True, exist_ok=True)
            url = 'sqlite:///' + path.as_posix()
        args = {'check_same_thread': False} if url.startswith('sqlite') else {}
        self.engine = create_engine(url, connect_args=args, pool_pre_ping=True)
        metadata.create_all(self.engine)

    def seed(self, rows, faq_rows):
        with self.engine.begin() as conn:
            for row in rows:
                conn.execute(delete(products).where(products.c.sku_id == row['sku_id'], products.c.brand == row['brand']))
                conn.execute(products.insert().values(sku_id=row['sku_id'], brand=row['brand'], product_code=row['product_code'], payload=dumps(row)))
            for row in faq_rows:
                conn.execute(delete(faqs).where(faqs.c.id == row['id']))
                conn.execute(faqs.insert().values(id=row['id'], brand=row['brand'], channel=row['channel'], payload=dumps(row)))

    def sku(self, brand, product_code):
        with self.engine.connect() as conn:
            return [json.loads(r[0]) for r in conn.execute(select(products.c.payload).where(products.c.brand == brand, products.c.product_code == product_code))]

    def faq_rows(self, brand, channel):
        with self.engine.connect() as conn:
            rows = [json.loads(r[0]) for r in conn.execute(select(faqs.c.payload).where(faqs.c.brand == brand, faqs.c.channel == channel))]
        return [r for r in rows if self.valid(r) and all(self.document_active(d, v) for d, v in r.get('dependencies', {}).items())]

    @staticmethod
    def valid(row):
        today = date.today().isoformat()
        return row.get('effective_from', '0000') <= today < row.get('effective_to', '9999')

    def document_active(self, doc_id, version):
        with self.engine.connect() as conn:
            rows = conn.execute(select(parents.c.payload).where(parents.c.doc_id == doc_id, parents.c.version == version, parents.c.active == True)).all()
            return any(self.valid(json.loads(row[0])) for row in rows)

    def stage(self, blocks):
        with self.engine.begin() as conn:
            for block in blocks:
                conn.execute(delete(parents).where(parents.c.id == block['id']))
                conn.execute(parents.insert().values(id=block['id'], doc_id=block['doc_id'], version=block['version'], active=False, payload=dumps(block)))

    def activate(self, doc_id, version):
        with self.engine.begin() as conn:
            conn.execute(update(parents).where(parents.c.doc_id == doc_id).values(active=False))
            conn.execute(update(parents).where(parents.c.doc_id == doc_id, parents.c.version == version).values(active=True))

    def parent(self, parent_id):
        with self.engine.connect() as conn:
            row = conn.execute(select(parents.c.payload).where(parents.c.id == parent_id, parents.c.active == True)).first()
        block = json.loads(row[0]) if row else None
        return block if block and self.valid(block) else None

    def active_parents(self):
        with self.engine.connect() as conn:
            rows = [json.loads(r[0]) for r in conn.execute(select(parents.c.payload).where(parents.c.active == True))]
        return [r for r in rows if self.valid(r)]
