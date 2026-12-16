import asyncio
import csv
import json

import yaml

from okta.tdi.external.backend.a2a.eval import Metric
from okta.tdi.external.common.http import http_client, fetch_json
from okta.tdi.external.eval.judge_eval import run_judge_eval, run_batch_judge_eval


async def judge_synth_eval(url: str):
    try:
        chats_count = 1
        chat_length = 7

        endpoint = f"{url}/v1/eval/judge/synth"
        response = await fetch_json(endpoint, payload={
            "chats_count": chats_count,
            "chat_length": chat_length
        }, timeout=3600)

        with open("synth_eval_result.json", "w") as f:
            json.dump(response, f, indent=4)
    finally:
        await http_client().close()


def eval_statistics(output_path: str, metrics_path: str):
    with open(metrics_path, "r", encoding="utf-8") as f:
        metrics = Metric.from_dict(yaml.safe_load(f))
    with open(output_path, "r") as f:
        csv_reader = csv.DictReader(f)
        scores = {m.id: [] for m in metrics}
        for row in csv_reader:
            for m in metrics:
                score = row[f"{m.id}_score"]
                if score:
                    scores[m.id].append(float(score))
        for m in metrics:
            metric_scores = sorted(scores[m.id])
            n = len(metric_scores)
            min_score = metric_scores[0]
            max_score = metric_scores[-1]
            p50_score = metric_scores[int(n / 2)]
            avg_score = sum(metric_scores) / len(metric_scores)
            print(f"\n{m.id} metric:")
            print(f"- avg: {avg_score:.3f}")
            print(f"- p50: {p50_score:.3f}")
            print(f"- min: {min_score:.3f}")
            print(f"- max: {max_score:.3f}")
        correlation = []
        for m0 in metrics:
            n = len(scores[m0.id])
            avg0 = sum(scores[m0.id]) / n
            row = []
            for m1 in metrics:
                if m0 == m1:
                    row.append(1.0)
                if m0 != m1:
                    avg1 = sum(scores[m1.id]) / n
                    scores0 = scores[m0.id]
                    scores1 = scores[m1.id]
                    n = min(len(scores0), len(scores1))
                    row.append(sum((scores0[i] - avg0) * (scores1[i] - avg1) for i in range(n)) / n)
            correlation.append(row)
        print("\nMetrics Correlation:")
        print(" " * 20, end="")
        print("  ".join([m.id for m in metrics]))
        for i, m in enumerate(metrics):
            print(f"{m.id} " + ' ' * (20 - len(m.id)) + "            ".join(f"{correlation[i][j]:.3f}" for j in range(len(metrics))))


if __name__ == "__main__":
    # print(json.dumps(asyncio.run(run_judge_eval(
    #     "http://localhost:8082",
    #     "What is causing the certificate_unknown(46) error with the Okta Radius Agent and how can it be resolved?",
    #     metrics_path="../eval/resources/baseline_metrics.yaml"
    # )), indent=4))
    output_path = "../eval_result_2026-05-27_0.csv"
    # asyncio.run(run_batch_judge_eval(
    #     "http://localhost:8082",
    #     dataset_path="../eval/resources/datasets/baseline_questions.csv",
    #     metrics_path="../eval/resources/baseline_metrics.yaml",
    #     output_path=output_path,
    #     concurrency=50, limit=None
    # ))
    eval_statistics(output_path,"../eval/resources/baseline_metrics.yaml")
    # asyncio.run(judge_synth_eval("http://localhost:8082"))
