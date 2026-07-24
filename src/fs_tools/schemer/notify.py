"""Веб-хук schemer: тонкая обёртка над общей логикой `shared.notify`."""
from __future__ import annotations

import logging

from ..shared import notify as shared_notify

PREFIX = "FSSCHEMER"
_LOG = logging.getLogger(__name__)

URL_KEY, TOKEN_KEY, TIMEOUT, load_webhook_config, send_webhook = shared_notify.make_mode_exports(
    prefix="FSSCHEMER",
    logger=_LOG,
    timeout=2.0,
)
