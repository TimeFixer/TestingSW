"""Streamlit-интерфейс для RAG-ассистента по материалам курса."""
import json

import pandas as pd
import streamlit as st

from rag import (
    EVAL_TEMPERATURE,
    GEN_TEMPERATURE,
    GIGACHAT_MODEL,
    GigaChatClient,
    RESULTS_DIR,
    evaluate_single,
    load_chunks,
    load_questions,
)

st.set_page_config(page_title="RAG-ассистент курса", layout="wide")
st.title("RAG-ассистент по материалам курса")

if "client" not in st.session_state:
    st.session_state.client = GigaChatClient()
if "results_by_topk" not in st.session_state:
    st.session_state.results_by_topk = {}

client = st.session_state.client
questions = load_questions()
chunks = load_chunks()


def render_result(r: dict) -> None:
    """Отображение полной карточки результата проверки одного вопроса."""
    if r.get("reference"):
        st.subheader("Эталонный ответ")
        st.write(r["reference"])

    st.subheader("Ответ ассистента")
    if r.get("answer_error"):
        st.error(f"Ошибка генерации: {r['answer_error']}")
    else:
        st.write(r["answer"] if r.get("answer") else "Ответ пуст.")

    st.subheader(f"Найденные фрагменты (top_k = {r['top_k']})")
    if r.get("contexts"):
        for c in r["contexts"]:
            st.markdown(f"**[{c['id']}]** {c['text']}")
            st.caption(f"Источник: {c['source']}")
    else:
        st.info("Релевантные фрагменты не найдены.")

    st.subheader("Метрики оценки")
    c1, c2, c3 = st.columns(3)
    cr = r.get("context_recall")
    faith = r.get("faithfulness")
    score = r.get("judge_score", -1)

    c1.metric("Context Recall (Ragas)", f"{cr:.2f}" if cr is not None else "Ошибка")
    c2.metric("Faithfulness (Ragas)", f"{faith:.2f}" if faith is not None else "Ошибка")
    c3.metric("LLM-as-a-judge (0/1/2)", f"{score}" if score >= 0 else "Ошибка")

    if r.get("context_recall_error"):
        st.error(f"Ошибка Context Recall: {r['context_recall_error']}")
    if r.get("faithfulness_error"):
        st.error(f"Ошибка Faithfulness: {r['faithfulness_error']}")
    if r.get("judge_error"):
        st.error(f"Ошибка судьи: {r['judge_error']}")
    elif r.get("judge_explanation"):
        st.info(f"**Объяснение судьи:** {r['judge_explanation']}")


with st.sidebar:
    st.header("Настройки")
    top_k = st.selectbox("top_k (число фрагментов)", [1, 3], index=1)
    st.markdown("---")
    st.markdown(f"**Модель:** `{GIGACHAT_MODEL}`")
    st.markdown("**Поиск:** BM25")
    st.markdown(f"**Temp (генерация / оценка):** `{GEN_TEMPERATURE}` / `{EVAL_TEMPERATURE}`")
    st.markdown(f"**Фрагментов:** {len(chunks)}")
    st.markdown(f"**Вопросов в наборе:** {len(questions)}")

mode = st.radio(
    "Режим работы:",
    ["Выбрать вопрос из набора", "Свой вопрос с эталоном", "Проверить все 10 вопросов"],
    horizontal=True,
)

if mode == "Выбрать вопрос из набора":
    q = st.selectbox(
        "Вопрос из тестового набора",
        questions,
        format_func=lambda x: (
            f"[{x['lab']} лаба{' | multi' if x.get('multi') else ''}] {x['question']}"
        ),
    )
    if st.button("Запустить проверку", type="primary"):
        with st.spinner("Ищем фрагменты, генерируем и оцениваем ответ..."):
            result = evaluate_single(
                client=client,
                question=q["question"],
                reference=q["answer"],
                top_k=top_k,
                q_meta=q,
            )
        st.session_state["last_single_result"] = result

    if "last_single_result" in st.session_state:
        render_result(st.session_state["last_single_result"])

elif mode == "Свой вопрос с эталоном":
    user_q = st.text_area("Ваш вопрос")
    user_ref = st.text_area("Эталонный ответ")
    if st.button("Запустить проверку", type="primary"):
        if not user_q.strip():
            st.warning("Введите вопрос.")
        else:
            with st.spinner("Ищем фрагменты, генерируем и оцениваем ответ..."):
                result = evaluate_single(
                    client=client,
                    question=user_q.strip(),
                    reference=user_ref.strip(),
                    top_k=top_k,
                )
            st.session_state["last_custom_result"] = result

    if "last_custom_result" in st.session_state:
        render_result(st.session_state["last_custom_result"])

else:
    st.subheader(f"Сводка по всем {len(questions)} вопросам (top_k = {top_k})")
    col_run, col_load = st.columns(2)

    with col_run:
        run_all = st.button(
            f"Запустить проверку всех вопросов (top_k={top_k})",
            type="primary",
        )
    with col_load:
        saved_path = RESULTS_DIR / f"run_topk{top_k}.json"
        load_saved = st.button(
            f"Загрузить сохранённый прогон (run_topk{top_k}.json)",
            disabled=not saved_path.exists(),
        )

    if run_all:
        all_results = []
        progress = st.progress(0.0)
        status = st.empty()
        for i, q in enumerate(questions):
            status.text(f"Обработка {i + 1}/{len(questions)}: {q['question'][:70]}...")
            res = evaluate_single(
                client=client,
                question=q["question"],
                reference=q["answer"],
                top_k=top_k,
                q_meta=q,
            )
            all_results.append(res)
            progress.progress((i + 1) / len(questions))
        status.empty()
        st.session_state.results_by_topk[top_k] = all_results
        st.success(f"Проверка завершена для top_k = {top_k}.")

    if load_saved:
        with open(saved_path, encoding="utf-8") as f:
            st.session_state.results_by_topk[top_k] = json.load(f)
        st.success(f"Загружены результаты из {saved_path.name}.")

    if top_k in st.session_state.results_by_topk:
        res_list = st.session_state.results_by_topk[top_k]

        df = pd.DataFrame(
            [
                {
                    "ID": r["id"],
                    "Лаба": r["lab"],
                    "Multi": "Да" if r.get("multi") else "Нет",
                    "Вопрос": r["question"],
                    "Context Recall": (
                        f"{r['context_recall']:.2f}"
                        if r.get("context_recall") is not None
                        else "Ошибка"
                    ),
                    "Faithfulness": (
                        f"{r['faithfulness']:.2f}"
                        if r.get("faithfulness") is not None
                        else "Ошибка"
                    ),
                    "Судья": (
                        str(r["judge_score"]) if r.get("judge_score", -1) >= 0 else "Ошибка"
                    ),
                }
                for r in res_list
            ]
        )
        st.dataframe(df, hide_index=True)

        crs = [r["context_recall"] for r in res_list if r.get("context_recall") is not None]
        fs = [r["faithfulness"] for r in res_list if r.get("faithfulness") is not None]
        js = [r["judge_score"] for r in res_list if r.get("judge_score", -1) >= 0]

        c1, c2, c3 = st.columns(3)
        c1.metric("Ср. Context Recall", f"{sum(crs) / len(crs):.2f}" if crs else "—")
        c2.metric("Ср. Faithfulness", f"{sum(fs) / len(fs):.2f}" if fs else "—")
        c3.metric("Ср. балл судьи", f"{sum(js) / len(js):.2f}" if js else "—")

        st.markdown("---")
        st.subheader("Детали по выбранному вопросу")
        idx = st.selectbox(
            "Выберите вопрос",
            range(len(res_list)),
            format_func=lambda i: (
                f"#{res_list[i]['id']} [Лаба {res_list[i]['lab']}] {res_list[i]['question']}"
            ),
        )
        render_result(res_list[idx])
    else:
        st.info(
            f"Для top_k = {top_k} пока нет результатов. "
            "Запустите проверку или загрузите сохранённый прогон."
        )
