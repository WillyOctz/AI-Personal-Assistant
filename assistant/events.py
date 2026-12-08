import json
import queue
import threading
import time
from collections import deque

NOTICE_KINDS = {"notify"}
_subscribers = set()
_lock = threading.Lock()
_next_id = 1
_history = deque(maxlen=50) # dissapear after apps restart

def publish(kind, data=None):
    global _next_id
    data = data or {}
    with _lock:
        head = ""
        if kind in NOTICE_KINDS:
            _history.append({"id": _next_id, "kind": kind, "data": data, "ts": time.time()})
            head = f"id: {_next_id}\n"
            _next_id += 1
        payload = f"{head}event: {kind}\ndata: {json.dumps(data)}\n\n"
        for q in list(_subscribers):
            try:
                q.put_nowait(payload)
            except queue.Full:
                pass
            
def history(since=0):
    with _lock:
        return [dict(i) for i in _history if i["id"] > since]
    
def last_id():
    with _lock:
        return _next_id - 1
    
def clear():
    with _lock:
        _history.clear()
            
def stream():
    q = queue.Queue(maxsize=100)
    with _lock:
        _subscribers.add(q)
        
    try:
        yield ": connected\n\n"
        while True:
            try:
                yield q.get(timeout=15)
            except queue.Empty:
                yield ": ping\n\n"
                
    finally:
        with _lock:
            _subscribers.discard(q)