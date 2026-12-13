"""Retry temporary transport failures independently of search broadening."""

from collections import OrderedDict
from concurrent.futures import Future
from functools import wraps
from threading import Lock
from time import monotonic, sleep

import httpx

import quota


def get_jobs(url, **kwargs):
    if quota.hosted() and url.startswith("https://api.adzuna.com/"):
        quota.reserve("adzuna")
        response = httpx.get(url, **kwargs)
        response.raise_for_status()
        return response
    for attempt in range(3):
        delay = 0.5 * 2**attempt
        try:
            response = httpx.get(url, **kwargs)
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt == 2:
                raise
        else:
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                response.raise_for_status()
                return response
            retry = response.headers.get("Retry-After")
            if retry:
                if not retry.isdigit() or int(retry) > 5:
                    response.raise_for_status()
                delay = max(delay, int(retry))
        sleep(delay)


def shared_lookup(ttl=900, size=32, *, cacheable=bool, timeout=75):
    """Share identical public listings across in-flight callers and short revisits."""

    def decorate(fn):
        cache = OrderedDict()
        pending = {}
        lock = Lock()

        @wraps(fn)
        def lookup(*args, **kwargs):
            key = (args, tuple(sorted(kwargs.items())))
            with lock:
                if key in cache:
                    expires, rows = cache[key]
                    if expires > monotonic():
                        cache.move_to_end(key)
                        return rows
                    del cache[key]
                owner = key not in pending
                if owner:
                    pending[key] = Future()
                future = pending[key]
            if not owner:
                return future.result(timeout=timeout)
            try:
                result = fn(*args, **kwargs)
                with lock:
                    if cacheable(result):
                        cache[key] = (monotonic() + ttl, result)
                        if len(cache) > size:
                            cache.popitem(last=False)
                future.set_result(result)
                return result
            except BaseException as exc:
                future.set_exception(exc)
                raise
            finally:
                with lock:
                    pending.pop(key, None)

        return lookup

    return decorate
