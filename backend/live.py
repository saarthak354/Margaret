"""Read-only previews. A receipt binds the text to this session and audio prefix.

Only the browser holds the short-lived receipt. There is no server-side draft
history to clear or accidentally score. A failed check always falls back to
transcribing the complete recording.
"""

import hashlib
import hmac
import json
import secrets
import time

import numpy as np

from .preprocessing import RATE

_SECRET = secrets.token_bytes(32)


def issue(key, version, raw, samples, text):
    fields = [version, time.monotonic(), len(raw), len(samples), text]
    body = json.dumps(fields, separators=(",", ":"))
    return body + "." + _signature(key, body, raw)


def _signature(key, body, audio):
    message = key.encode() + b"\0" + body.encode() + hashlib.sha256(audio).digest()
    return hmac.digest(_SECRET, message, "sha256").hex()


def verified_text(receipt, key, version, raw, samples):
    if not receipt or len(receipt) > 8192:
        return None
    body, _, signature = receipt.rpartition(".")
    try:
        v, created, size, n, text = json.loads(body)
        if not isinstance(size, int) or not 0 < size <= len(raw):
            return None
        if not hmac.compare_digest(
            signature.encode(), _signature(key, body, raw[:size]).encode()
        ):
            return None
    except (ValueError, TypeError, RecursionError):
        return None
    if v != version or not 0 <= time.monotonic() - created < 35:
        return None
    if not 0 < n <= len(samples) or len(samples) - n > RATE:
        return None
    # Never reuse a prefix if speech continued, even if the client detector
    # missed a late correction. Compare 20 ms windows at the decoded rate.
    tail = samples[n:]
    window = RATE // 50
    if any(
        np.mean(tail[i : i + window] ** 2) > 0.007**2
        for i in range(0, len(tail), window)
    ):
        return None
    return text
