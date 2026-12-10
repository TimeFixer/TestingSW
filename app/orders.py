from sqlalchemy.orm import Session
from kafka import KafkaProducer

from app.kafka import ORDERS_TOPIC
from app.models import Order


def process_order(session: Session, producer: KafkaProducer, order: Order, topic: str = ORDERS_TOPIC) -> Order:
    """
    Сохраняет заказ в базу данных и отправляет событие о новом заказе в Kafka.
    """
    session.add(order)
    session.commit()
    session.refresh(order)

    event_payload = {
        "id": order.id,
        "item_name": order.item_name,
        "quantity": order.quantity,
    }

    future = producer.send(topic, value=event_payload)
    future.get(timeout=10)
    producer.flush()

    return order