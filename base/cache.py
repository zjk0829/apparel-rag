import json
import time
from threading import RLock

class MemoryTTL:
    """单进程演示后端。full模式必须使用Redis。"""
    def __init__(self):
        self.values = {}
        self.lock = RLock()
    def get(self, key):
        with self.lock:
            value, deadline = self.values.get(key, (None, 0))
            if deadline <= time.monotonic():
                self.values.pop(key, None)
                return None
            return json.loads(value)
    def put(self, key, value, ttl):
        with self.lock:
            self.values[key] = (json.dumps(value, ensure_ascii=False), time.monotonic() + ttl)
    def delete(self, key):
        with self.lock:
            self.values.pop(key, None)
    def clear_faq(self):
        with self.lock:
            for key in list(self.values):
                if key.startswith('faq:'):
                    self.values.pop(key)

class RedisTTL:
    def __init__(self, url):
        from redis import Redis
        self.client = Redis.from_url(url, decode_responses=True, socket_timeout=3)
        self.client.ping()
    def get(self, key):
        value = self.client.get('apparel:' + key)
        return json.loads(value) if value else None
    def put(self, key, value, ttl):
        self.client.set('apparel:' + key, json.dumps(value, ensure_ascii=False), ex=ttl)
    def delete(self, key):
        self.client.delete('apparel:' + key)
    def clear_faq(self):
        for key in self.client.scan_iter('apparel:faq:*'):
            self.client.delete(key)
