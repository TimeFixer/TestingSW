import uuid
from locust import HttpUser, task, SequentialTaskSet, between


class BlogUser(HttpUser):
    """Виртуальный пользователь блога для Locust.

    Параметры запуска (указываются в веб-UI Locust, а не хардкодятся):
      Host        : http://localhost:5000
      Users       : 20
      Spawn rate  : 2 /сек
      Run time    : 1m
    """

    host = "http://localhost:5000"  # дефолт; в UI переопределяется полем Host
    wait_time = between(1, 3)       # пауза между выборами задач (реалистичность)

    def on_start(self):
        """Выполняется один раз при старте каждого виртуального пользователя."""
        self.username = f"user_{uuid.uuid4()}"
        self.created_post_id = None

    class CreateReadFlow(SequentialTaskSet):
        """Последовательный бизнес-поток: создать пост -> прочитать его по id.

        Выполняется строго по порядку: create_post, затем read_created_post.
        После последнего шага SequentialTaskSet завершается и управление
        возвращается планировщику BlogUser, поэтому пользователь не
        блокируется навечно и может взять любую другую взвешенную задачу.
        """

        @task
        def create_post(self):
            """Шаг 1: POST /posts, проверить статус 201, безопасно извлечь id."""
            payload = {
                "author": self.user.username,
                "title": f"Post by {self.user.username}",
                "content": "Created during load test",
            }
            response = self.user.client.post(
                "/posts",
                json=payload,
                name="POST /posts",
                catch_response=True,
            )
            if response.status_code == 201:
                try:
                    self.created_post_id = response.json().get("id")
                except Exception:
                    self.created_post_id = None
                    response.failure("Ответ не является валидным JSON")
                if self.created_post_id is None:
                    response.failure("В ответе 201 отсутствует поле id")
            else:
                response.failure(f"Ожидался статус 201, получен {response.status_code}")

        @task
        def read_created_post(self):
            """Шаг 2: GET /posts/<id> с группировкой статистики name="/posts/[id]"."""
            post_id = getattr(self, "created_post_id", None)
            if post_id is None:
                # Создание не вернуло id — пропускаем чтение, чтобы не ломать поток
                return
            self.user.client.get(
                f"/posts/{post_id}",
                name="/posts/[id]",
            )

    @task(5)
    def list_posts(self):
        """Чтение списка всех постов (GET /posts). Вес = 5."""
        self.client.get("/posts", name="GET /posts")

    @task(3)
    def get_post_one(self):
        """Чтение поста с id=1 (GET /posts/1). Вес = 3."""
        self.client.get("/posts/1", name="GET /posts/1")

    # Явный список задач с весами. Явный список приоритетнее автосбора декораторами,
    # поэтому для точных весов задаём кортежи (задача, вес):
    #   последовательный сценарий  -> 1
    #   GET /posts                 -> 5
    #   GET /posts/1               -> 3
    # SequentialTaskSet (CreateReadFlow) корректно сочетается по весам с
    # обычными методами и не блокирует пользователя после завершения Sequences.
    tasks = [
        (CreateReadFlow, 1),
        (list_posts, 5),
        (get_post_one, 3),
    ]
