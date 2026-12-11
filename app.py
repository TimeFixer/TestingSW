"""Streamlit интерфейс для RAG-ассистента."""
import json
import os
import glob
import streamlit as st
from rag import GigaChatClient, load_questions, load_chunks, BM25Search, rag_answer, evaluate_context_recall, evaluate_faithfulness, llm_judge

st.set_page_config(page_title="RAG-ассистент курса", layout="wide")
st.title("RAG-ассистент по материалам курса")

if "client" not in st.session_state:
    st.session_state.client = GigaChatClient()
client = st.session_state.client

questions = load_questions()
chunks = load_chunks()

with st.sidebar:
    st.header("Настройки")
    top_k = st.selectbox("top_k (число фрагментов)", [1, 3], index=1)
    st.markdown("---")
    st.markdown("**Модель:** `GigaChat`")
    st.markdown("**Поиск:** BM25")
    st.markdown(f"Фрагментов: {len(chunks)}")
    st.markdown(f"Вопросов: {len(questions)}")

mode = st.radio("Режим:", ["Выбрать вопрос из набора", "Свой вопрос с эталоном", "Проверить все 10 вопросов"])

if mode == "Выбрать вопрос из набора":
    q = st.selectbox("Вопрос", questions, format_func=lambda x: f"[{x['lab']} лаба] {x['question']}")
    if st.button("Запустить проверку", type="primary"):
        with st.spinner("Ищем фрагменты и генерируем ответ..."):
            answer, found = rag_answer(client, q["question"], top_k=top_k)
            cr, cr_err = evaluate_context_recall(client, q["question"], q["answer"], found)
            faith, faith_err = evaluate_faithfulness(client, q["question"], answer, found)
            score, expl, err = llm_judge(client, q["question"], q["answer"], answer)

        st.subheader("Эталонный ответ")
        st.write(q["answer"])

        st.subheader("Ответ ассистента")
        st.write(answer if answer else "Не удалось сгенерировать ответ.")

        st.subheader("Найденные фрагменты")
        if found:
            for c in found:
                st.markdown(f"**[{c['id']}]** {c['text']}")
                st.caption(f"Источник: {c['source']}")
        else:
            st.info("Фрагменты не найдены.")

        st.subheader("Метрики")
        c1, c2, c3 = st.columns(3)
        c1.metric("Context Recall", f"{cr:.2f}" if cr is not None else f"ошибка: {cr_err}")
        c2.metric("Faithfulness", f"{faith:.2f}" if faith is not None else f"ошибка: {faith_err}")
        c3.metric("Судья (0/1/2)", f"{score}" if score >= 0 else f"ошибка: {err}")
        if expl:
            st.caption(f"Судья: {expl}")

elif mode == "Свой вопрос с эталоном":
    user_q = st.text_area("Ваш вопрос")
    user_ref = st.text_area("Эталонный ответ")
    if st.button("Запустить проверку", type="primary") and user_q:
        with st.spinner("Ищем фрагменты и генерируем ответ..."):
            answer, found = rag_answer(client, user_q, top_k=top_k)
            cr, cr_err = evaluate_context_recall(client, user_q, user_ref, found) if user_ref else (None, "нет эталона")
            faith, faith_err = evaluate_faithfulness(client, user_q, answer, found)
            score, expl, err = llm_judge(client, user_q, user_ref or "", answer)

        st.subheader("Ответ ассистента")
        st.write(answer)

        st.subheader("Найденные фрагменты")
        for c in found:
            st.markdown(f"**[{c['id']}]** {c['text']}")
            st.caption(c["source"])

        st.subheader("Метрики")
        st.write(f"Context Recall: {cr:.2f}" if cr is not None else f"ошибка: {cr_err}")
        st.write(f"Faithfulness: {faith:.2f}" if faith is not None else f"ошибка: {faith_err}")
        st.write(f"Судья: {score} — {expl}" if score >= 0 else f"ошибка: {err}")

else:  # проверить все
    st.subheader("Сводка по всем вопросам")
    if st.button("Запустить проверку всех 10 вопросов", type="primary"):
        all_results = []
        progress = st.progress(0)
        for i, q in enumerate(questions):
            answer, found = rag_answer(client, q["question"], top_k=top_k)
            cr, cr_err = evaluate_context_recall(client, q["question"], q["answer"], found)
            faith, faith_err = evaluate_faithfulness(client, q["question"], answer, found)
            score, expl, err = llm_judge(client, q["question"], q["answer"], answer)
            all_results.append({
                "id": q["id"], "lab": q["lab"], "question": q["question"],
                "reference": q["answer"], "answer": answer,
                "contexts": found,
                "context_recall": cr, "faithfulness": faith,
                "judge_score": score, "judge_expl": expl,
                "cr_err": cr_err, "faith_err": faith_err, "judge_err": err,
            })
            progress.progress((i + 1) / len(questions))

        st.session_state["all_results"] = all_results
        st.success("Проверка завершена.")

    if "all_results" in st.session_state:
        res = st.session_state["all_results"]
        # сводная таблица
        import pandas as pd
        df = pd.DataFrame([{
            "id": r["id"], "лаба": r["lab"], "вопрос": r["question"][:60] + "...",
            "CR": f"{r['context_recall']:.2f}" if r["context_recall"] is not None else "err",
            "F": f"{r['faithfulness']:.2f}" if r["faithfulness"] is not None else "err",
            "судья": r["judge_score"] if r["judge_score"] >= 0 else "err",
        } for r in res])
        st.dataframe(df, use_container_width=True)

        # средние
        crs = [r["context_recall"] for r in res if r["context_recall"] is not None]
        fs = [r["faithfulness"] for r in res if r["faithfulness"] is not None]
        js = [r["judge_score"] for r in res if r["judge_score"] >= 0]
        c1, c2, c3 = st.columns(3)
        c1.metric("ср. Context Recall", f"{sum(crs)/len(crs):.2f}" if crs else "—")
        c2.metric("ср. Faithfulness", f"{sum(fs)/len(fs):.2f}" if fs else "—")
        c3.metric("ср. судья", f"{sum(js)/len(js):.2f}" if js else "—")

        st.markdown("---")
        st.subheader("Детали по вопросу")
        sel = st.selectbox("Выберите вопрос", res, format_func=lambda x: f"[{x['lab']}] {x['question']}")
        r = res[res.index(sel)]
        st.write("**Эталон:**", r["reference"])
        st.write("**Ответ ассистента:**", r["answer"])
        st.write("**КонтекстRecall:**", r["context_recall"], "| **Faithfulness:**", r["faithfulness"], "| **Судья:**", r["judge_score"])
        if r["judge_expl"]:
            st.caption(r["judge_expl"])
        st.write("**Найденные фрагменты:**")
        for c in r["contexts"]:
            st.markdown(f"- [{c['id']}] {c['text']}  _(источник: {c['source']})_")
