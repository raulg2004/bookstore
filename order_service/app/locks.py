#the problem is that a saga has no isolation, so other orders can see its half-finished data
#for example, order A reserves the last copies of a book and order B is refused, then A's payment
#fails and the copies come back, so B was refused for nothing
#
#the fix will be while a saga runs for a book, mark that book "in use" in Redis and another order for the
#same book gets HTTP 409 right away and the mark is removed when the saga ends (COMPLETED/CANCELLED)
import logging
import os
import redis
from sqlalchemy import event
from sqlalchemy.orm import Session

log = logging.getLogger("order.locks")

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
LOCK_TTL_SECONDS = int(os.environ.get("LOCK_TTL_SECONDS", "60"))
KEY_PREFIX = "lock:book:"
_client: redis.Redis | None = None

#delete the key only if it still belongs to us
_RELEASE_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""

def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)
    return _client

def _key(book_id: int) -> str:
    return f"{KEY_PREFIX}{book_id}"

    #we try to lock the book for this order
    #returns None if we got the lock, otherwise the id of the order that holds it.
    #SET NX EX is atomic, so only one caller can win, even when orders arrive at the same moment.
def acquire_book(book_id: int, order_id: int) -> int | None:
    r = get_client()
    for _ in range(2):  #the second round only happens if the lock expired between our two calls
        if r.set(_key(book_id), str(order_id), nx=True, ex=LOCK_TTL_SECONDS):
            log.info("Order %s took the lock on book %s, so its a no unfortunately", order_id, book_id)
            return None
        holder = r.get(_key(book_id))
        if holder is not None:
            return int(holder)
    return -1

    #give the lock back, but only if this order still owns it
def release_book(book_id: int, order_id: int) -> bool:
    try:
        freed = bool(get_client().eval(_RELEASE_SCRIPT, 1, _key(book_id), str(order_id)))
    except redis.RedisError as exc:
        log.warning("Could not release the lock on book %s (it will expire on its own): %s", book_id, exc)
        return False
    if freed:
        log.info("Order %s released the lock on book %s", order_id, book_id)
    return freed

    #release the lock only after the DB transaction that finishes the saga has committed
    #on a rollback the message is retried and the saga isn't done, so the book stays locked
def release_after_commit(db: Session, book_id: int, order_id: int) -> None:
    event.listen(db, "after_commit", lambda _session: release_book(book_id, order_id), once=True)

def list_locks() -> list[dict]:
    r = get_client()
    return [
        {"book_id": int(k.removeprefix(KEY_PREFIX)), "held_by_order": int(r.get(k) or -1), "expires_in_seconds": r.ttl(k)}
        for k in sorted(r.scan_iter(f"{KEY_PREFIX}*"))
    ]
