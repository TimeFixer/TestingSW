import logging
from sqlalchemy import select

from app.models import Order
from app.notifications import consume_and_notify
from app.orders import process_order
from tests.factories import OrderFactory


def test_order_creation_and_notification_flow(db_session, kafka_producer, kafka_consumer, caplog):
    caplog.set_level(logging.INFO)

    # 1. С помощью фабрики создаём несколько объектов Order и сохраняем их в тестовую БД
    initial_orders = OrderFactory.create_batch(3)
    assert len(initial_orders) == 3

    db_count_before = db_session.query(Order).count()
    assert db_count_before == 3

    # 2. Создаём новый заказ с помощью фабрики (без предварительного сохранения в БД)
    # и вызываем функцию сервиса orders
    new_order = OrderFactory.build()
    processed_order = process_order(
        session=db_session,
        producer=kafka_producer,
        order=new_order,
    )

    # 3. Убеждаемся, что в БД появилась корректная запись о заказе
    stmt = select(Order).where(Order.id == processed_order.id)
    saved_order = db_session.scalar(stmt)

    assert saved_order is not None
    assert saved_order.id == processed_order.id
    assert saved_order.item_name == new_order.item_name
    assert saved_order.quantity == new_order.quantity
    assert db_session.query(Order).count() == 4

    # 4. Вызываем функцию сервиса notifications и читаем сообщение из целевого топика
    received_message = consume_and_notify(kafka_consumer)

    # 5. Убеждаемся, что полученное сообщение корректно и содержит id и item_name заказа
    assert received_message is not None
    assert received_message["id"] == saved_order.id
    assert received_message["item_name"] == saved_order.item_name
    assert received_message["quantity"] == saved_order.quantity

    # Проверяем, что сервис notifications залогировал информацию о заказе
    assert f"id={saved_order.id}" in caplog.text
    assert f"item_name='{saved_order.item_name}'" in caplog.text