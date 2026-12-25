import logging

from celery import shared_task
from django.core.cache import cache

from .services import REFRESH_LOCK, FxUnavailable, refresh_rates

logger = logging.getLogger(__name__)


@shared_task(ignore_result=True)
def refresh_fx_rates():
    try:
        count = refresh_rates()
    except FxUnavailable as exc:
        logger.warning("Exchange rate refresh failed: %s", exc)
        return
    finally:
        # Allow another attempt soon if this one failed; a success makes rates fresh anyway.
        cache.delete(REFRESH_LOCK)
    logger.info("Exchange rates refreshed for %s currencies", count)
