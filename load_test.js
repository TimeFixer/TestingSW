import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  // Профиль нагрузки: рост -> удержание -> спад.
  stages: [
    { duration: "1m", target: 50 },  // плавный рост до 50 VUs за 1 мин
    { duration: "1m", target: 50 },  // удержание 50 VUs в течение 1 мин
    { duration: "30s", target: 0 },  // плавное снижение до 0 VUs за 30 сек
  ],

  // Пороги (thresholds). Важный нюанс k6: встроенная метрика `checks`
  // считает ДОЛЮ УСПЕШНЫХ проверок (rate от 0 до 1), а не долю ошибок.
  // Поэтому требование «доля проваленных проверок < 1%» эквивалентно
  // условию, что доля успешных проверок > 0.99, т.е. 'rate>0.99'.
  thresholds: {
    checks: ["rate>0.99"], // <1% проваленных проверок (успешных > 99%)
    'http_req_duration{name:"GET /posts"}': ["p(95)<500"],  // p95 GET < 500 мс
    'http_req_duration{name:"POST /posts"}': ["p(95)<2000"], // p95 POST < 2000 мс
  },
};

// Смешанный сценарий: ~90% GET /posts, ~10% POST /posts.
export default function () {
  if (Math.random() < 0.9) {
    // 90% итераций: получение списка постов
    const resGet = http.get("http://localhost:5000/posts", {
      tags: { name: "GET /posts" },
    });
    check(resGet, {
      "GET /posts status is 200": (r) => r.status === 200,
    });
  } else {
    // 10% итераций: создание нового поста
    const payload = JSON.stringify({
      author: "k6_user",
      title: "k6 load test post",
      content: "Created by k6 stress test",
    });
    const resPost = http.post("http://localhost:5000/posts", payload, {
      headers: { "Content-Type": "application/json" },
      tags: { name: "POST /posts" },
    });
    check(resPost, {
      "POST /posts status is 201": (r) => r.status === 201,
    });
  }

  sleep(1); // пауза между итерациями для реалистичности
}
