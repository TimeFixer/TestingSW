# Лабораторная работа №4: RAG-ассистент по материалам курса

Цель — разработать RAG-ассистент по материалам первых трёх лабораторных работ и проверить его через веб-интерфейс, определив, где возникает ошибка: при поиске или при формировании ответа.

## Структура
- `data/chunks.json` — фрагменты материалов с ссылками на источники (по 3+ на каждую лабу)
- `data/questions.json` — 10 тестовых вопросов с эталонными ответами (минимум 3 на лабу, 2 многфрагментных)
- `rag.py` — BM25-поиск, генерация через GigaChat, метрики Context Recall / Faithfulness, LLM-as-a-judge
- `evaluate.py` — прогон набора при top_k=1 и top_k=3, результаты в `results/`
- `app.py` — Streamlit веб-интерфейс
- `results/run_topk1.json`, `results/run_topk3.json` — результаты двух прогонов

## Модель GigaChat
Название модели: **`GigaChat`** (задаётся через `GIGACHAT_MODEL`, по умолчанию `GigaChat`).

## Переменные окружения

GigaChat API требует аутентификации. `GIGACHAT_CREDENTIALS` — это `base64(client_id:client_secret)` из личного кабинета GigaChat (developers.sber.ru).

### Linux / WSL
```bash
export GIGACHAT_CREDENTIALS="<base64 client_id:client_secret>"
export GIGACHAT_SCOPE="GIGACHAT_API_PERS"
export GIGACHAT_MODEL="GigaChat"
```

### Windows (PowerShell, текущая сессия)
```powershell
$env:GIGACHAT_CREDENTIALS="<base64 client_id:client_secret>"
$env:GIGACHAT_SCOPE="GIGACHAT_API_PERS"
$env:GIGACHAT_MODEL="GigaChat"
```

### Windows (CMD, текущая сессия)
```cmd
set GIGACHAT_CREDENTIALS=<base64 client_id:client_secret>
set GIGACHAT_SCOPE=GIGACHAT_API_PERS
set GIGACHAT_MODEL=GigaChat
```

### Навсегда (Windows, один раз)
```powershell
setx GIGACHAT_CREDENTIALS "<base64 client_id:client_secret>"
setx GIGACHAT_SCOPE "GIGACHAT_API_PERS"
setx GIGACHAT_MODEL "GigaChat"
```

## Команда запуска
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Как работает
1. Вопрос ищется по фрагментам через BM25 (top_k выбирается в интерфейсе: 1 или 3).
2. Найденные фрагменты + вопрос передаются в GigaChat. Модель отвечает только по фрагментам или сообщает о недостатке информации.
3. Рассчитываются метрики:
   - **Context Recall** — покрывают ли найденные фрагменты эталонный ответ (0–1).
   - **Faithfulness** — подтверждается ли ответ ассистента найденными фрагментами (0–1).
   - **LLM-as-a-judge** — балл 0/1/2 + объяснение одним предложением.
4. Прогон выполняется дважды (top_k=1 и top_k=3), результаты сохраняются в JSON.

## Проверка
На защите запускают один тест через веб-интерфейс при обоих значениях top_k, показывают сводку по 10 вопросам и объясняют полученные оценки. Ошибка при расчёте метрики отображается в интерфейсе.
