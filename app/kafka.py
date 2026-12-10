import json
import time

from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import NoBrokersAvailable

ORDERS_TOPIC = "orders_topic"

KAFKA_CONNECT_RETRIES = 15
KAFKA_CONNECT_DELAY_SEC = 1.0


def create_producer(bootstrap_servers: str) -> KafkaProducer:
    last_error: Exception | None = None
    for attempt in range(1, KAFKA_CONNECT_RETRIES + 1):
        try:
            return KafkaProducer(
                bootstrap_servers=bootstrap_servers,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                request_timeout_ms=30000,
                api_version_auto_timeout_ms=30000,
            )
        except NoBrokersAvailable as exc:
            last_error = exc
            time.sleep(KAFKA_CONNECT_DELAY_SEC)
    assert last_error is not None
    raise last_error


def create_consumer(bootstrap_servers: str, topic: str = ORDERS_TOPIC, group_id: str = "notifications_group") -> KafkaConsumer:
    last_error: Exception | None = None
    for attempt in range(1, KAFKA_CONNECT_RETRIES + 1):
        try:
            return KafkaConsumer(
                topic,
                bootstrap_servers=bootstrap_servers,
                group_id=group_id,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                consumer_timeout_ms=10000,
                request_timeout_ms=30000,
                api_version_auto_timeout_ms=30000,
            )
        except NoBrokersAvailable as exc:
            last_error = exc
            time.sleep(KAFKA_CONNECT_DELAY_SEC)
    assert last_error is not None
    raise last_error