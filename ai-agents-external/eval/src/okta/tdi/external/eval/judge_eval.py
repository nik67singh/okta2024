import asyncio
import csv
import os
from asyncio import TaskGroup
from typing import Any

import yaml

from okta.tdi.external.common.http import fetch_json
from okta.tdi.external.common.utils import logger

log = logger(__name__)


async def run_judge_eval(base_url: str, question: str, metrics_path: str) -> dict:
    with open(metrics_path, "r", encoding="utf-8") as f:
        metrics = yaml.safe_load(f)
    endpoint = f"{base_url}/v1/eval/judge/query"
    return await fetch_json(endpoint, payload={"input_content": question, "metrics": metrics}, timeout=3600)


async def run_batch_judge_eval(base_url: str,
                               dataset_path: str,
                               metrics_path: str,
                               output_path: str,
                               concurrency: int = 1,
                               limit: int | None = None):

    with open(metrics_path, "r", encoding="utf-8") as f:
        metrics = yaml.safe_load(f)

    exclude = set()
    is_resumed = False
    if os.path.isfile(output_path):
        # resuming from the existing output
        with open(output_path, "r", encoding="utf-8") as f:
            csv_reader = csv.DictReader(f)
            for row in csv_reader:
                exclude.add(int(row["index"]))
            is_resumed = csv_reader.fieldnames is not None

    with open(output_path, "a", newline="") as out_file:
        csv_writer = csv.writer(out_file)
        writer_lock = asyncio.Lock()
        metric_names = list(metrics.keys())
        if not is_resumed:
            scores_header = [f"{m}_score" for m in metric_names]
            reasoning_header = [f"{m}_reasoning" for m in metric_names]
            csv_writer.writerow(["index", "question", "answer", *scores_header, *reasoning_header])

        with open(dataset_path, "r", encoding="utf-8") as in_file:
            csv_reader = csv.DictReader(in_file)
            reader_lock = asyncio.Lock()
            async with TaskGroup() as tg:
                for _ in range(concurrency):
                    tg.create_task(run_judge_eval_worker(
                        base_url=base_url,
                        metric_names=metric_names, metrics=metrics,
                        reader=csv_reader, reader_lock=reader_lock,
                        writer=csv_writer, writer_lock=writer_lock,
                        exclude=exclude, limit=limit
                    ))


async def run_judge_eval_worker(base_url: str,
                                metric_names: list[str], metrics: dict,
                                reader: csv.DictReader, reader_lock: asyncio.Lock,
                                writer: Any, writer_lock: asyncio.Lock,
                                exclude: set[int], limit: int | None = None):
    endpoint = f"{base_url}/v1/eval/judge/query"
    while True:
        index = -1
        try:
            row = None
            async with reader_lock:
                row = next(reader)
                index = reader.line_num - 1
                if limit is not None and index > limit:
                    break
                if index in exclude:
                    log.info(f"Skipping row {index}")
                    continue
            if row is None:
                break
            response = await fetch_json(endpoint, payload={"input_content": row["question"], "metrics": metrics}, timeout=3600)
            async with writer_lock:
                writer.writerow([
                    index,  # index
                    row["question"],
                    response["output_content"],
                    *[response["verdict"]["scores"][m] for m in metric_names],
                    *[response["verdict"]["reasoning"][m] for m in metric_names]
                ])
            log.info(f"Judged row {index}")
        except StopIteration:
            break
        except Exception as e:
            print(f"Error processing row {index}: {e}")
            continue
