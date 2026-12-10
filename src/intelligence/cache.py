"""Optional Redis cache with content-version keys and graceful degradation."""
import json
import logging
import os

logger = logging.getLogger(__name__)


class AnalysisCache:
    def __init__(self, url):
        from redis import Redis
        self.client = Redis.from_url(url, socket_connect_timeout=.4, socket_timeout=.4, decode_responses=True)
        self.prefix = "review-intelligence:analysis:"

    @classmethod
    def from_environment(cls):
        url = os.getenv("REVIEW_REDIS_URL")
        return cls(url) if url else None

    def get(self, key):
        from redis.exceptions import RedisError
        try:
            value = self.client.get(self.prefix + key)
            return json.loads(value) if value else None
        except (RedisError, ValueError) as error:
            logger.warning("analysis_cache_read_degraded error_type=%s", type(error).__name__)
            return None

    def put(self, key, value):
        from redis.exceptions import RedisError
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(encoded) > 2 * 1024 * 1024:
            return
        try:
            self.client.set(self.prefix + key, encoded, ex=900)
        except RedisError as error:
            logger.warning("analysis_cache_write_degraded error_type=%s", type(error).__name__)

    def close(self):
        self.client.close()
