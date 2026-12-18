import uuid
from locust import HttpUser, SequentialTaskSet, between, task


class BlogUser(HttpUser):
    """Виртуальный пользователь блога для Locust.

    Параметры запуска (указываются в веб-UI Locust):
      Host        : http://127.0.0.1:5000
      Users       : 20
      Spawn rate  : 2 /сек
      Run time    : 1m
    """

    host = "http://127.0.0.1:5000"
    wait_time = between(1, 3)

    def on_start(self):
        """Выполняется один раз при старте каждого виртуального пользователя."""
        self.username = f"user_{uuid.uuid4()}"

    class CreateReadFlow(SequentialTaskSet):
        """Последовательный бизнес-поток: создать пост -> прочитать его по id."""

        def on_start(self):
            self.created_post_id = None

        @task
        def create_post(self):
            """Шаг 1: POST /posts, проверить статус 201, безопасно извлечь id."""
            self.created_post_id = None
            payload = {
                "author": self.user.username,
                "title": f"Post by {self.user.username}",
                "content": "Created during load test",
            }
            with self.client.post(
                "/posts",
                json=payload,
                name="/posts",
                catch_response=True,
            ) as response:
                if response.status_code == 201:
                    try:
                        post_id = response.json().get("id")
                    except ValueError:
                        response.failure("Ответ не является валидным JSON")
                        return

                    if post_id is None:
                        response.failure("В ответе 201 отсутствует поле id")
                    else:
                        self.created_post_id = post_id
                        response.success()
                else:
                    response.failure(
                        f"Ожидался статус 201, получен {response.status_code}"
                    )

        @task
        def read_created_post(self):
            """Шаг 2: GET /posts/<id>, затем выход обратно в BlogUser."""
            if self.created_post_id is not None:
                self.client.get(
                    f"/posts/{self.created_post_id}",
                    name="/posts/[id]",
                )
            # Возвращаем управление планировщику BlogUser
            self.interrupt()

    def list_posts(self):
        """Чтение списка всех постов (GET /posts). Вес = 5."""
        self.client.get("/posts", name="/posts")

    def get_post_one(self):
        """Чтение поста с id=1 (GET /posts/1). Вес = 3."""
        self.client.get("/posts/1", name="/posts/1")

    # Явный список задач без дублирующих @task на методах — точные веса 1 : 5 : 3
    tasks = [
        (CreateReadFlow, 1),
        (list_posts, 5),
        (get_post_one, 3),
    ]
