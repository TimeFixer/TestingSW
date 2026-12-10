import factory
from app.models import Order


class OrderFactory(factory.alchemy.SQLAlchemyModelFactory):
    class Meta:
        model = Order
        sqlalchemy_session = None  # Сессия прокидывается динамически в фикстуре
        sqlalchemy_session_persistence = "commit"

    item_name = factory.Faker("word")
    quantity = factory.Faker("random_int", min=1, max=50)