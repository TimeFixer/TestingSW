"""RAG-ассистент: BM25-поиск + генерация и оценка через GigaChat."""
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import time
import uuid

from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

CHUNKS_PATH = BASE_DIR / "data" / "chunks.json"
QUESTIONS_PATH = BASE_DIR / "data" / "questions.json"
RESULTS_DIR = BASE_DIR / "results"

GIGACHAT_AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_CHAT_URL = "https://api.giga.chat/v1/chat/completions"
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat")

# Одинаковые настройки генерации и оценки для всех прогонов (top_k=1 и top_k=3)
GEN_TEMPERATURE = 0.2
EVAL_TEMPERATURE = 0.01
MAX_TOKENS = 1000


class GigaChatClient:
    def __init__(self):
        self.credentials = os.getenv("GIGACHAT_CREDENTIALS", "").strip()
        self.scope = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip()
        self.model = GIGACHAT_MODEL
        self._token = None
        self._token_expires_at = 0.0

    def _get_token(self, force_refresh: bool = False) -> str:
        if not self.credentials:
            raise RuntimeError("Не задан GIGACHAT_CREDENTIALS в файле .env")

        if not force_refresh and self._token and time.time() < self._token_expires_at:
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

    def chat(
        self,
        messages: list[dict],
        temperature: float = GEN_TEMPERATURE,
        max_tokens: int = MAX_TOKENS,
        retries: int = 2,
    ) -> str:
        force_refresh = False
        last_error = None

        for attempt in range(retries + 1):
            try:
                token = self._get_token(force_refresh=force_refresh)
                force_refresh = False

                r = requests.post(
                    GIGACHAT_CHAT_URL,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json={
                        "model": self.model,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                    verify=False,
                    timeout=60,
                )
                if r.status_code == 401 and attempt < retries:
                    force_refresh = True
                    continue
                if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue

                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"].strip()
            except requests.RequestException as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                else:
                    raise

        raise RuntimeError(f"Ошибка запроса к GigaChat: {last_error}")


def load_chunks() -> list[dict]:
    with open(CHUNKS_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_questions() -> list[dict]:
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        return json.load(f)


def tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class BM25Search:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        corpus = [tokenize(c["text"]) for c in chunks]
        self.bm25 = BM25Okapi(corpus)

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        scores = self.bm25.get_scores(q_tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [self.chunks[i] for i in ranked[:top_k] if scores[i] > 0]


@lru_cache(maxsize=1)
def get_search_index() -> BM25Search:
    return BM25Search(load_chunks())


def rag_answer(client: GigaChatClient, query: str, top_k: int = 3) -> tuple[str, list[dict]]:
    found = get_search_index().search(query, top_k=top_k)

    if not found:
        return "Информации недостаточно для ответа.", []

    context = "\n\n".join(
        f"[{c['id']}] {c['text']} (источник: {c['source']})" for c in found
    )

    prompt = (
        "Ты RAG-ассистент по материалам курса. Ответь на вопрос, используя ТОЛЬКО "
        "приведённые ниже фрагменты. Не добавляй факты от себя. "
        "Если в фрагментах недостаточно данных для ответа — так и напиши. "
        "Ссылки на источники указывай в формате [id].\n\n"
        f"Вопрос: {query}\n\n"
        f"Фрагменты:\n{context}\n\n"
        "Ответ:"
    )
    answer = client.chat(
        [{"role": "user", "content": prompt}],
        temperature=GEN_TEMPERATURE,
    )
    return answer, found


def _extract_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", cleaned, re.S)
    if match:
        data = json.loads(match.group(0))
        if isinstance(data, dict):
            return data

    raise ValueError(f"Ответ не содержит валидный JSON-объект: {text[:200]}")


def _parse_bool(value) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "yes", "да", "1"):
            return True
        if v in ("false", "no", "нет", "0"):
            return False
    return None


def _compute_statement_ratio(raw_text: str) -> float:
    data = _extract_json(raw_text)
    statements = data.get("statements")
    if not isinstance(statements, list) or not statements:
        raise ValueError(f"В JSON отсутствует непустой список 'statements': {raw_text[:200]}")

    valid = 0
    supported = 0
    for item in statements:
        if not isinstance(item, dict):
            continue
        flag = _parse_bool(item.get("supported"))
        if flag is not None:
            valid += 1
            if flag:
                supported += 1

    if valid == 0:
        raise ValueError(f"Не найдены булевы флаги 'supported': {raw_text[:200]}")

    return round(supported / valid, 4)


def evaluate_context_recall(
    client: GigaChatClient,
    question: str,
    ground_truth: str,
    contexts: list[dict],
) -> tuple[float | None, str | None]:
    """Context Recall (Ragas): доля тезисов эталонного ответа, покрытых контекстом."""
    if not ground_truth or not ground_truth.strip():
        return None, "Не задан эталонный ответ"
    if not contexts:
        return 0.0, None

    ctx = "\n".join(f"- [{c['id']}] {c['text']}" for c in contexts)
    prompt = (
        "Ты оцениваешь метрику Ragas Context Recall.\n"
        "1. Разбей эталонный ответ на отдельные атомарные утверждения.\n"
        "2. Для каждого утверждения определи, подтверждается ли оно приведёнными фрагментами (true/false).\n"
        "Верни ТОЛЬКО валидный JSON без пояснений вида:\n"
        '{"statements": [{"text": "утверждение 1", "supported": true}, '
        '{"text": "утверждение 2", "supported": false}]}\n\n'
        f"Вопрос: {question}\n"
        f"Эталонный ответ: {ground_truth}\n"
        f"Найденные фрагменты:\n{ctx}"
    )
    try:
        raw = client.chat([{"role": "user", "content": prompt}], temperature=EVAL_TEMPERATURE)
        return _compute_statement_ratio(raw), None
    except Exception as exc:
        return None, str(exc)


def evaluate_faithfulness(
    client: GigaChatClient,
    question: str,
    answer: str,
    contexts: list[dict],
) -> tuple[float | None, str | None]:
    """Faithfulness (Ragas): доля утверждений ответа ассистента, подтверждённых контекстом."""
    if not answer or not answer.strip():
        return None, "Пустой ответ ассистента"

    low = answer.lower()
    is_refusal = any(
        phrase in low
        for phrase in ("информации недостаточно", "недостаточно информации", "нет информации")
    )
    if not contexts:
        return (1.0 if is_refusal else 0.0), None

    ctx = "\n".join(f"- [{c['id']}] {c['text']}" for c in contexts)
    prompt = (
        "Ты оцениваешь метрику Ragas Faithfulness.\n"
        "1. Разбей ответ ассистента на отдельные фактические утверждения.\n"
        "2. Для каждого утверждения проверь, вытекает ли оно строго из найденных фрагментов (true/false).\n"
        "Если ассистент честно сообщает, что информации недостаточно, и не выдумывает факты — отметь supported: true.\n"
        "Верни ТОЛЬКО валидный JSON без пояснений вида:\n"
        '{"statements": [{"text": "утверждение 1", "supported": true}, '
        '{"text": "утверждение 2", "supported": false}]}\n\n'
        f"Вопрос: {question}\n"
        f"Ответ ассистента: {answer}\n"
        f"Найденные фрагменты:\n{ctx}"
    )
    try:
        raw = client.chat([{"role": "user", "content": prompt}], temperature=EVAL_TEMPERATURE)
        return _compute_statement_ratio(raw), None
    except Exception as exc:
        return None, str(exc)


def llm_judge(
    client: GigaChatClient,
    question: str,
    ground_truth: str,
    answer: str,
) -> tuple[int, str, str | None]:
    """LLM-as-a-judge: балл 0/1/2 + объяснение одним предложением."""
    if not ground_truth or not ground_truth.strip():
        return -1, "", "Не задан эталонный ответ"
    if not answer or not answer.strip():
        return -1, "", "Пустой ответ ассистента"

    prompt = (
        "Сравни ответ ассистента с эталонным ответом по смыслу и поставь балл:\n"
        "0 — ответ отсутствует или содержит существенную ошибку;\n"
        "1 — ответ верный, но неполный;\n"
        "2 — ответ верный и полный.\n"
        "Объясни оценку ровно одним предложением.\n"
        "Верни ТОЛЬКО валидный JSON вида:\n"
        '{"score": 2, "explanation": "Одно предложение с объяснением."}\n\n'
        f"Вопрос: {question}\n"
        f"Эталон: {ground_truth}\n"
        f"Ответ ассистента: {answer}"
    )
    try:
        raw = client.chat([{"role": "user", "content": prompt}], temperature=EVAL_TEMPERATURE)
    except Exception as exc:
        return -1, "", str(exc)

    # Попытка 1: строгий JSON
    try:
        data = _extract_json(raw)
        score = int(data["score"])
        explanation = str(data.get("explanation", "")).strip()
        if score in (0, 1, 2) and explanation:
            return score, explanation, None
    except Exception:
        pass

    # Попытка 2: запасной разбор текста (с очисткой Markdown **...**)
    clean = re.sub(r"[*_`]", "", raw)
    m_score = re.search(r"(?:БАЛЛ|SCORE)\s*[:\-]\s*([012])\b", clean, re.I)
    m_expl = re.search(r"(?:ОБЪЯСНЕНИЕ|EXPLANATION)\s*[:\-]\s*(.+)", clean, re.I | re.S)
    if m_score:
        score = int(m_score.group(1))
        explanation = m_expl.group(1).strip().splitlines()[0] if m_expl else clean.strip()
        return score, explanation, None

    return -1, "", f"Не удалось разобрать ответ судьи: {raw[:200]}"


def evaluate_single(
    client: GigaChatClient,
    question: str,
    reference: str,
    top_k: int = 3,
    q_meta: dict | None = None,
) -> dict:
    """Единый цикл: поиск + генерация + Ragas (CR, Faithfulness) + LLM-as-a-judge."""
    q_meta = q_meta or {}
    answer = ""
    answer_err = None
    found: list[dict] = []

    try:
        answer, found = rag_answer(client, question, top_k=top_k)
    except Exception as exc:
        answer_err = str(exc)

    cr, cr_err = evaluate_context_recall(client, question, reference, found)
    if answer_err:
        faith, faith_err = None, f"Пропущено из-за ошибки генерации: {answer_err}"
        score, expl, judge_err = -1, "", f"Пропущено из-за ошибки генерации: {answer_err}"
    else:
        faith, faith_err = evaluate_faithfulness(client, question, answer, found)
        score, expl, judge_err = llm_judge(client, question, reference, answer)

    return {
        "id": q_meta.get("id"),
        "lab": q_meta.get("lab"),
        "multi": q_meta.get("multi", False),
        "question": question,
        "reference": reference,
        "top_k": top_k,
        "model": client.model,
        "answer": answer,
        "answer_error": answer_err,
        "contexts": [
            {"id": c["id"], "source": c["source"], "text": c["text"]} for c in found
        ],
        "context_recall": cr,
        "context_recall_error": cr_err,
        "faithfulness": faith,
        "faithfulness_error": faith_err,
        "judge_score": score,
        "judge_explanation": expl,
        "judge_error": judge_err,
    }
