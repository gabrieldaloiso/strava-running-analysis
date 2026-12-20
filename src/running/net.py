"""One retry after a network failure, shared by the Garmin download and the Google Sheets publish."""

import time
from collections.abc import Callable
from typing import TypeVar

import requests
from google.auth.exceptions import TransportError

T = TypeVar("T")
WAIT_S = 60
# TransportError is the form google-auth gives to a network failure while it gets a token.
NETWORK_ERRORS = (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError, TransportError)


def retry_once(fn: Callable[[], T]) -> T:
    """Run fn. After a network error or a timeout, wait and run it once more. A second failure is raised."""
    try:
        return fn()
    except NETWORK_ERRORS as exc:
        print(f"network error ({type(exc).__name__}), one retry in {WAIT_S} s", flush=True)
        time.sleep(WAIT_S)
        return fn()
