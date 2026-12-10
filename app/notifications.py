import logging
import time
from typing import Any

from kafka import KafkaConsumer

logger = logging.getLogger(__name__)


def consume_and_notify(consumer: KafkaConsumer, timeout_sec: float = 25.0) -> dict[str, Any] | None:
    """
    Читает первое сообщение о новом заказе из топика Kafka и логирует его.

    Явный цикл consumer.poll() используется вместо итератора: консьюмеру нужно
    время на вступление в группу и назначение партиции, после чего чтение
    сбрасывается в начало топика (seek_to_beginning), чтобы не пропустить
    сообщения, отправленные до старта этого консьюмера.
    """
    # Дожидаемся, пока консьюмер вступит в группу и получит назначение партиции.
    assign_deadline = time.time() + timeout_sec
    while time.time() < assign_deadline:
        consumer.poll(timeout_ms=1000)
        if consumer.assignment():
            break

    # Читаем с самого начала топика, чтобы не пропустить сообщения,
    # отправленные до старта этого консьюмера.
    consumer.seek_to_beginning()

    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        records = consumer.poll(timeout_ms=1000)
        for _topic_partition, messages in records.items():
            for message in messages:
                order_data = message.value
                logger.info(
                    "Получено уведомление о новом заказе: id=%s, item_name='%s', quantity=%s",
                    order_data.get("id"),
                    order_data.get("item_name"),
                    order_data.get("quantity"),
                )
                return order_data

    return None
