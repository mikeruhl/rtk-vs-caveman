"""
Main evaluation runner for RTK vs Caveman token cost comparison.

Sends standardized prompts to Claude via Google Vertex AI under
different conditions, records exact token counts from API response
metadata, and saves all raw results for analysis.

Supports resume: if interrupted, re-run and it skips completed calls.

Usage:
    pip install -r requirements.txt
    gcloud auth application-default login
    python eval/runner.py

Environment:
    EVAL_MODEL              Model to use (default: claude-sonnet-4-6)
    EVAL_REPS               Repetitions per condition (default: 3)
    GOOGLE_CLOUD_PROJECT    GCP project (default: cmp-opal-dev-tbon)
    GOOGLE_CLOUD_REGION     Region (default: us-east5)
"""

from __future__ import annotations

import datetime as dt
import json
import random
import time

from anthropic import AnthropicVertex

from config import (
    FIXTURES_DIR,
    MAX_TOKENS,
    MODEL,
    PROCESSED_DIR,
    PROMPTS_FILE,
    RATE_LIMIT_DELAY,
    RAW_DIR,
    REPETITIONS,
    SEED,
    TEMPERATURE,
    VERTEX_PROJECT,
    VERTEX_REGION,
)
from conditions import CONDITIONS, Condition
from rtk_simulator import compress

# Incremental save file — survives crashes
CHECKPOINT_FILE = RAW_DIR / "checkpoint.jsonl"


def load_prompts() -> list[dict]:
    return json.loads(PROMPTS_FILE.read_text(encoding="utf-8"))


def load_fixture(filename: str) -> str:
    path = FIXTURES_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Fixture not found: {path}")
    return path.read_text(encoding="utf-8")


def load_completed() -> set[str]:
    """Load keys of already-completed runs from checkpoint file."""
    if not CHECKPOINT_FILE.exists():
        return set()
    completed = set()
    for line in CHECKPOINT_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                entry = json.loads(line)
                key = f"{entry['prompt_id']}|{entry['condition_id']}|{entry.get('repetition', 0)}"
                completed.add(key)
            except (json.JSONDecodeError, KeyError):
                pass
    return completed


def append_checkpoint(result: dict) -> None:
    """Append a single result to checkpoint file (crash-safe)."""
    with open(CHECKPOINT_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")


def build_user_message(prompt_def: dict, condition: Condition) -> str:
    """Build the full user message: prompt + tool output (possibly compressed)."""
    fixture_text = load_fixture(prompt_def["fixture"])

    if condition.process_fixture and condition.rtk_mode:
        fixture_text = compress(fixture_text, mode=condition.rtk_mode)

    return f"{prompt_def['prompt']}\n\n```\n{fixture_text}\n```"


def run_single(
    client: AnthropicVertex,
    prompt_def: dict,
    condition: Condition,
) -> dict:
    """Run a single API call and return results."""
    user_message = build_user_message(prompt_def, condition)

    kwargs: dict = {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "temperature": TEMPERATURE,
        "messages": [{"role": "user", "content": user_message}],
    }
    if condition.system_prompt:
        kwargs["system"] = condition.system_prompt

    start = time.monotonic()
    response = client.messages.create(**kwargs)
    elapsed_ms = (time.monotonic() - start) * 1000

    response_text = ""
    for block in response.content:
        if block.type == "text":
            response_text += block.text

    return {
        "prompt_id": prompt_def["id"],
        "prompt_name": prompt_def["name"],
        "condition_id": condition.id,
        "condition_name": condition.name,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
        "response_text": response_text,
        "latency_ms": round(elapsed_ms, 1),
        "model": response.model,
        "stop_reason": response.stop_reason,
    }


def main() -> None:
    client = AnthropicVertex(
        project_id=VERTEX_PROJECT,
        region=VERTEX_REGION,
    )

    prompts = load_prompts()
    print(f"Vertex AI: project={VERTEX_PROJECT}, region={VERTEX_REGION}")
    print(f"Loaded {len(prompts)} prompts, {len(CONDITIONS)} conditions, {REPETITIONS} reps")
    print(f"Model: {MODEL}, Temperature: {TEMPERATURE}")

    # Build run schedule: (prompt, condition, rep) tuples
    schedule = []
    for prompt_def in prompts:
        for condition in CONDITIONS:
            for rep in range(REPETITIONS):
                schedule.append((prompt_def, condition, rep))

    # Randomize order (deterministic seed — same order every run)
    rng = random.Random(SEED)
    rng.shuffle(schedule)

    total = len(schedule)

    # Resume support: skip already-completed runs
    completed = load_completed()
    if completed:
        print(f"Resuming: {len(completed)}/{total} already complete")

    remaining = [
        (i, p, c, r) for i, (p, c, r) in enumerate(schedule)
        if f"{p['id']}|{c.id}|{r}" not in completed
    ]
    print(f"Remaining API calls: {len(remaining)}")
    print()

    # Ensure output dirs exist
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    # Run remaining
    n_success = len(completed)
    n_errors = 0
    for seq, (i, prompt_def, condition, rep) in enumerate(remaining):
        label = f"[{seq + 1 + len(completed)}/{total}] {prompt_def['id']}×{condition.id}×rep{rep}"
        print(f"  {label}...", end="", flush=True)

        try:
            result = run_single(client, prompt_def, condition)
            result["repetition"] = rep
            result["run_index"] = i
            append_checkpoint(result)
            n_success += 1
            print(
                f" in={result['input_tokens']}, out={result['output_tokens']}, "
                f"total={result['total_tokens']}, {result['latency_ms']:.0f}ms"
            )
        except Exception as e:
            print(f" ERROR: {e}")
            error_entry = {
                "prompt_id": prompt_def["id"],
                "condition_id": condition.id,
                "repetition": rep,
                "run_index": i,
                "error": str(e),
            }
            append_checkpoint(error_entry)
            n_errors += 1

        time.sleep(RATE_LIMIT_DELAY)

    # Finalize: read all checkpoint entries, write final results file
    all_results = []
    for line in CHECKPOINT_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                all_results.append(json.loads(line))
            except json.JSONDecodeError:
                pass

    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    metadata = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "model": MODEL,
        "api": "vertex_ai",
        "project": VERTEX_PROJECT,
        "region": VERTEX_REGION,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "repetitions": REPETITIONS,
        "seed": SEED,
        "n_prompts": len(prompts),
        "n_conditions": len(CONDITIONS),
        "n_total_runs": total,
        "n_successful": sum(1 for r in all_results if "error" not in r),
        "n_errors": sum(1 for r in all_results if "error" in r),
        "conditions": [
            {"id": c.id, "name": c.name, "description": c.description}
            for c in CONDITIONS
        ],
    }

    output = {"metadata": metadata, "results": all_results}
    out_path = RAW_DIR / f"run_{timestamp}.json"
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResults saved to {out_path}")
    print(f"Successful: {metadata['n_successful']}/{total}, Errors: {metadata['n_errors']}")


if __name__ == "__main__":
    main()
