"""RAG-ассистент: BM25-поиск + генерация через GigaChat."""
import json
import os
import re
import time
import uuid
from pathlib import Path
import requests
import urllib3
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

load_dotenv(Path(__file__).parent / ".env")

CHUNKS_PATH = os.path.join("data", "chunks.json")
QUESTIONS_PATH = os.path.join("data", "questions.json")

GIGACHAT_AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_CHAT_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat")

class GigaChatClient:
    def __init__(self):
        self.credentials = os.getenv("GIGACHAT_CREDENTIALS", "")
        self.scope = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
        self._token = None
        self._token_expires_at = 0

    def _get_token(self):
        if self._token and time.time() < self._token_expires_at:
            return self._token

        r = requests.post(
            GIGACHAT_AUTH_URL,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "RqUID": str(uuid.uuid4()),
                "Authorization": f"Basic {self.credentials}",
            },
            data={"scope": self.scope},
            verify=False,
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        self._token = data["access_token"]
        self._token_expires_at = (data.get("expires_at", 0) / 1000) - 60
        return self._token

    def chat(self, messages, temperature=0.2, max_tokens=1000):
        token = self._get_token()
        r = requests.post(
            GIGACHAT_CHAT_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={
                "model": GIGACHAT_MODEL,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            verify=False,
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def load_chunks():
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_questions():
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        return json.load(f)


def tokenize(text):
    return re.findall(r"\w+", text.lower())


class BM25Search:
    def __init__(self, chunks):
        self.chunks = chunks
        corpus = [tokenize(c["text"]) for c in chunks]
        self.bm25 = BM25Okapi(corpus)

    def search(self, query, top_k=3):
        q_tokens = tokenize(query)
        scores = self.bm25.get_scores(q_tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [self.chunks[i] for i in ranked[:top_k] if scores[i] > 0]


def rag_answer(client, query, top_k=3):
    chunks = load_chunks()
    search = BM25Search(chunks)
    found = search.search(query, top_k=top_k)

    if not found:
        return "Информации недостаточно для ответа.", []

    context = "\n\n".join(f"[{c['id']}] {c['text']} (источник: {c['source']})" for c in found)

    prompt = (
        "Ответь на вопрос, используя только приведённые фрагменты. "
        "Если информации недостаточно — скажи это прямо. "
        "Ссылки на источники указывай в формате [id].\n\n"
        f"Вопрос: {query}\n\n"
        f"Фрагменты:\n{context}\n\n"
        "Ответ:"
    )
    answer = client.chat([{"role": "user", "content": prompt}])
    return answer, found


def evaluate_context_recall(client, question, ground_truth, contexts):
    """Context Recall (Ragas): покрывает ли контекст эталонный ответ."""
    ctx = "\n".join(f"- {c['text']}" for c in contexts)
    prompt = (
        "Оцени Context Recall от 0 до 1: насколько найденные фрагменты покрывают эталонный ответ.\n"
        f"Вопрос: {question}\n"
        f"Эталонный ответ: {ground_truth}\n"
        f"Найденные фрагменты:\n{ctx}\n"
        "Верни только число от 0 до 1 (например, 0.8)."
    )
    try:
        val = float(re.search(r"1\.0|0\.\d+|1|0", client.chat([{"role": "user", "content": prompt}])).group())
        return min(max(val, 0.0), 1.0), None
    except Exception as e:
        return None, str(e)


def evaluate_faithfulness(client, question, answer, contexts):
    """Faithfulness (Ragas): подтверждается ли ответ фрагментами."""
    ctx = "\n".join(f"- {c['text']}" for c in contexts)
    prompt = (
        "Оцени Faithfulness от 0 до 1: насколько ответ ассистента подтверждается найденными фрагментами.\n"
        f"Вопрос: {question}\n"
        f"Ответ ассистента: {answer}\n"
        f"Найденные фрагменты:\n{ctx}\n"
        "Верни только число от 0 до 1 (например, 0.8)."
    )
    try:
        val = float(re.search(r"1\.0|0\.\d+|1|0", client.chat([{"role": "user", "content": prompt}])).group())
        return min(max(val, 0.0), 1.0), None
    except Exception as e:
        return None, str(e)


def llm_judge(client, question, ground_truth, answer):
    """LLM-as-a-judge: балл 0/1/2 + одно предложение объяснения."""
    prompt = (
        "Сравни ответ ассистента с эталоном по смыслу. Поставь балл: "
        "0 — ответ отсутствует или существенная ошибка; "
        "1 — верный, но неполный; "
        "2 — верный и полный. "
        "Верни формат: БАЛЛ: <цифра>. ОБЪЯСНЕНИЕ: <одно предложение>.\n"
        f"Вопрос: {question}\n"
        f"Эталон: {ground_truth}\n"
        f"Ответ ассистента: {answer}"
    )
    try:
        text = client.chat([{"role": "user", "content": prompt}])
        m = re.search(r"БАЛЛ:\s*(\d)", text)
        score = int(m.group(1)) if m else -1
        expl = re.search(r"ОБЪЯСНЕНИЕ:\s*(.+)", text, re.S)
        explanation = expl.group(1).strip() if expl else text.strip()
        return score, explanation, None
    except Exception as e:
        return -1, "", str(e)
