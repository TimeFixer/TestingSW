"""Прогон оценки: top_k=1 и top_k=3, результаты в results/."""
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from rag import GigaChatClient, load_questions, rag_answer, evaluate_context_recall, evaluate_faithfulness, llm_judge

RESULTS_DIR = os.path.join("results")
os.makedirs(RESULTS_DIR, exist_ok=True)


def run(top_k):
    client = GigaChatClient()
    questions = load_questions()
    results = []
    for q in questions:
        answer, found = rag_answer(client, q["question"], top_k=top_k)

        cr, cr_err = evaluate_context_recall(client, q["question"], q["answer"], found)
        faith, faith_err = evaluate_faithfulness(client, q["question"], answer, found)
        judge_score, judge_expl, judge_err = llm_judge(client, q["question"], q["answer"], answer)

        results.append({
            "id": q["id"],
            "lab": q["lab"],
            "question": q["question"],
            "reference": q["answer"],
            "multi": q["multi"],
            "top_k": top_k,
            "answer": answer,
            "contexts": [{"id": c["id"], "source": c["source"], "text": c["text"]} for c in found],
            "context_recall": cr,
            "context_recall_error": cr_err,
            "faithfulness": faith,
            "faithfulness_error": faith_err,
            "judge_score": judge_score,
            "judge_explanation": judge_expl,
            "judge_error": judge_err,
        })
    return results


if __name__ == "__main__":
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    for tk in (1, 3):
        res = run(tk)
        path = os.path.join(RESULTS_DIR, f"run_topk{tk}_{ts}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(f"top_k={tk}: saved {path}")

    # latest symlinks-like copies
    for tk in (1, 3):
        res = run(tk)
        path = os.path.join(RESULTS_DIR, f"run_topk{tk}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(f"top_k={tk}: saved {path}")
