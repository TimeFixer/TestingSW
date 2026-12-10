import pytest
from testcontainers.community.kafka import KafkaContainer
from testcontainers.community.postgres import PostgresContainer

from app.db import Base, get_engine, get_session_factory
from app.kafka import ORDERS_TOPIC, create_consumer, create_producer
from tests.factories import OrderFactory


@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("postgres:16-alpine") as postgres:
        yield postgres


@pytest.fixture(scope="session")
def kafka_container():
    with KafkaContainer("confluentinc/cp-kafka:7.6.1") as kafka:
        yield kafka


@pytest.fixture(scope="function")
def db_session(postgres_container):
    db_url = postgres_container.get_connection_url()
    engine = get_engine(db_url)
    Base.metadata.create_all(bind=engine)

    SessionLocal = get_session_factory(engine)
    session = SessionLocal()

    # Привязываем тестовую сессию к фабрике factory-boy
    OrderFactory._meta.sqlalchemy_session = session

    yield session

    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _bootstrap_servers(kafka_container) -> str:
    # Docker Desktop на Windows пробрасывает порты только на IPv4 (127.0.0.1),
    # а kafka-python-ng по имени "localhost" может Attempt connect к IPv6 (::1),
    # что приводит к NoBrokersAvailable. Явно используем IPv4.
    return kafka_container.get_bootstrap_server().replace("localhost", "127.0.0.1")


@pytest.fixture(scope="function")
def kafka_producer(kafka_container):
    bootstrap_servers = _bootstrap_servers(kafka_container)
    producer = create_producer(bootstrap_servers)
    yield producer
    producer.close()


@pytest.fixture(scope="function")
def kafka_consumer(kafka_container):
    bootstrap_servers = _bootstrap_servers(kafka_container)
    consumer = create_consumer(bootstrap_servers, topic=ORDERS_TOPIC)
    yield consumer
    consumer.close()