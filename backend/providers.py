"""Retry temporary transport failures independently of search broadening."""

from time import sleep
import httpx


def get_jobs(url, **kwargs):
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
