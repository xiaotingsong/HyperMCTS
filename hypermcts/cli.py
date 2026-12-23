from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from .client import ChatClient, ModelError
from .data import Case, check_case, load_cases
from .reporting import evaluate_cart, summarize
from .search import HyperMCTS


def positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="hypermcts", description="Hypergraph-augmented tree search")
    commands = root.add_subparsers(dest="domain", required=True)
    for domain in ("shopping", "travel"):
        cmd = commands.add_parser(
            domain, help=f"Run DeepPlanning {domain}", formatter_class=argparse.ArgumentDefaultsHelpFormatter
        )
        cmd.add_argument("--data-root", type=Path, required=True, help="Dataset or domain directory")
        if domain == "shopping":
            cmd.add_argument("--level", choices=(1, 2, 3), type=int, default=1, help="Shopping level")
        else:
            cmd.add_argument("--language", choices=("en", "zh"), default="en", help="Travel language")
        subset = cmd.add_mutually_exclusive_group()
        subset.add_argument("--sample-id", action="append", help="Choose a case ID, repeat for multiple cases")
        subset.add_argument("--limit", type=positive, help="Run the first N cases")
        subset.add_argument("--all", action="store_true", help="Run the full split, default is the first case")
        cmd.add_argument("--check-data", action="store_true", help="Check files without making model calls")
        cmd.add_argument("--evaluate", action="store_true", help="Score the final prediction separately")
        cmd.add_argument("--output", type=Path, help="New JSONL file, default is standard output")
        cmd.add_argument("--workers", type=positive, default=1, help="Concurrent cases")
        cmd.add_argument("--model", help="Override HYPERMCTS_MODEL")
        cmd.add_argument("--judge-model", help="Override HYPERMCTS_JUDGE_MODEL")
        cmd.add_argument("--timeout", type=positive, default=120, help="HTTP socket timeout in seconds")
        cmd.add_argument("--max-tokens", type=positive, help="Optional response token cap")
        cmd.add_argument("--max-steps", type=positive, default=60 if domain == "shopping" else 80,
                         help="Limit on planning steps")
        cmd.add_argument("--iterations", type=positive, default=5, help="Search iterations")
        cmd.add_argument("--branches", type=positive, default=3, help="Children per expansion")
        cmd.add_argument("--exploration", type=float, default=1.414, help="Exploration coefficient")
        cmd.add_argument("--lambda-hyper", type=float, default=0.5 if domain == "shopping" else 0.3,
                         help="Weight of the hypergraph prior")
        cmd.add_argument("--merge-threshold", type=float, default=0.8, help="Use 1 for exact groups only")
        stop = cmd.add_mutually_exclusive_group()
        stop.add_argument("--stop-reward", type=float, default=0.95, help="Stop once this reward is reached")
        stop.add_argument("--no-early-stop", action="store_true", help="Use the full search budget")
    return root


def run_case(case: Case, args: argparse.Namespace) -> dict:
    options = {"timeout": args.timeout, "max_tokens": args.max_tokens}
    client = ChatClient.from_env(args.model, **options)
    judge_name = args.judge_model or os.getenv("HYPERMCTS_JUDGE_MODEL") or client.model
    judge = ChatClient.from_env(judge_name, **options)
    search = HyperMCTS(
        n_branches=args.branches,
        max_iterations=args.iterations,
        exploration_weight=args.exploration,
        lambda_hyper=args.lambda_hyper,
        merge_threshold=args.merge_threshold,
        stop_reward=None if args.no_early_stop else args.stop_reward,
    )
    config = dict(case_dir=case.directory, query=case.query, client=client, judge=judge, max_steps=args.max_steps)
    if args.domain == "shopping":
        from .shopping import ShoppingTask

        task = ShoppingTask(level=args.level, **config)
    else:
        from .travel import TravelTask

        task = TravelTask(meta_info=case.meta_info, language=args.language, **config)
    prediction, reward = search.search(task.initial_state, task.expand, task.rollout)
    record = {
        "domain": args.domain,
        "split": args.level if args.domain == "shopping" else args.language,
        "id": case.sample_id,
        "prediction": prediction,
        "reward": reward,
        "iterations": search.root.visits,
        "hyperedges": len(search.hypergraph.edges),
        "search_calls": client.calls + judge.calls,
    }
    if args.evaluate:
        if args.domain == "shopping":
            record["metrics"] = evaluate_cart(prediction, case.directory)
        else:
            from .travel.reward import evaluate_travel

            record["metrics"] = evaluate_travel(prediction, case.meta_info, case.directory, args.language, judge)
    record["model_calls"] = client.calls + judge.calls
    return record


def run(args: argparse.Namespace) -> None:
    split = args.level if args.domain == "shopping" else args.language
    limit = None if args.all or args.sample_id else (args.limit or 1)
    cases = load_cases(args.data_root, args.domain, split, args.sample_id, limit)
    for case in cases:
        check_case(case, args.domain, args.evaluate)
    if args.check_data:
        print(json.dumps({"domain": args.domain, "split": split, "checked": len(cases)}))
        return

    ChatClient.from_env(args.model)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
    stream = args.output.open("x", encoding="utf-8") if args.output else nullcontext(sys.stdout)
    records = []
    with stream as output, ThreadPoolExecutor(max_workers=args.workers) as pool:
        for record in pool.map(lambda case: run_case(case, args), cases):
            print(json.dumps(record, ensure_ascii=False, allow_nan=False), file=output, flush=True)
            records.append(record)
    print(json.dumps(summarize(records)), file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    try:
        run(cli.parse_args(argv))
    except (OSError, ModelError, ValueError, KeyError) as exc:
        cli.error(str(exc))
    return 0
