"""Пакетный прогон оценки: top_k=1 и top_k=3, сохранение результатов в results/."""
from datetime import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from rag import (
    GigaChatClient,
    RESULTS_DIR,
    evaluate_single,
    load_questions,
)


def run(client: GigaChatClient, questions: list[dict], top_k: int) -> list[dict]:
    results = []
    total = len(questions)
    for i, q in enumerate(questions, start=1):
        print(f"[top_k={top_k}] ({i}/{total}) Вопрос #{q['id']} (лаба {q['lab']})...")
        res = evaluate_single(
            client=client,
            question=q["question"],
            reference=q["answer"],
            top_k=top_k,
            q_meta=q,
        )
        results.append(res)
    return results


def print_summary(top_k: int, results: list[dict]) -> None:
    crs = [r["context_recall"] for r in results if r["context_recall"] is not None]
    fs = [r["faithfulness"] for r in results if r["faithfulness"] is not None]
    js = [r["judge_score"] for r in results if r["judge_score"] >= 0]
    errs = sum(
        1
        for r in results
        if r["answer_error"]
        or r["context_recall_error"]
        or r["faithfulness_error"]
        or r["judge_error"]
    )
    avg_cr = f"{sum(crs) / len(crs):.2f}" if crs else "—"
    avg_f = f"{sum(fs) / len(fs):.2f}" if fs else "—"
    avg_j = f"{sum(js) / len(js):.2f}" if js else "—"
    print(
        f"Итог top_k={top_k}: CR={avg_cr}, Faithfulness={avg_f}, "
        f"Судья={avg_j}/2, вопросов с ошибками={errs}/{len(results)}"
    )


if __name__ == "__main__":
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    client = GigaChatClient()
    questions = load_questions()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    for tk in (1, 3):
        res = run(client, questions, top_k=tk)
        print_summary(tk, res)

        for filename in (f"run_topk{tk}_{ts}.json", f"run_topk{tk}.json"):
            path = RESULTS_DIR / filename
            with open(path, "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False, indent=2)
            print(f"Сохранено: {path}")
