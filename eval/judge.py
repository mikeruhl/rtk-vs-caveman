"""
LLM-as-judge quality evaluator for RTK vs Caveman responses.

Reads raw results from eval/runner.py output, scores each response
on four dimensions using a blinded evaluation (no condition labels),
and saves quality scores alongside token data.

Usage:
    python eval/judge.py results/raw/run_TIMESTAMP.json
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from anthropic import AnthropicVertex

from config import (
    FIXTURES_DIR,
    MODEL,
    PROCESSED_DIR,
    PROMPTS_FILE,
    RATE_LIMIT_DELAY,
    VERTEX_PROJECT,
    VERTEX_REGION,
)

JUDGE_MODEL = "claude-sonnet-4-6"

JUDGE_SYSTEM = """You are an expert evaluator assessing the quality of AI assistant responses
to software engineering tasks. You will be given:
1. The original task prompt
2. The reference material (tool output / source code) the assistant was working with
3. The assistant's response

Score the response on these four dimensions (1-5 scale):

**Accuracy** (1-5): Are the technical claims correct? Does the response contain errors?
- 5: All claims correct, no errors
- 3: Mostly correct, minor inaccuracies
- 1: Major factual errors

**Completeness** (1-5): Does the response address the full question?
- 5: Thoroughly addresses all aspects
- 3: Covers main points, misses some details
- 1: Addresses only a fraction of the question

**Actionability** (1-5): Can the user act on this response without further questions?
- 5: Clear next steps, specific recommendations
- 3: Some guidance but vague in places
- 1: Too vague to act on

**Clarity** (1-5): Is the response understandable?
- 5: Clear and well-organized regardless of length
- 3: Understandable but could be clearer
- 1: Confusing or hard to follow

IMPORTANT: Brevity is NOT a penalty. A short, accurate, complete response scores higher
than a verbose one with the same content. Judge the substance, not the style.

Respond in this exact JSON format and nothing else:
{"accuracy": <1-5>, "completeness": <1-5>, "actionability": <1-5>, "clarity": <1-5>, "notes": "<brief justification>"}
"""


def load_prompts() -> dict[str, dict]:
    prompts = json.loads(PROMPTS_FILE.read_text(encoding="utf-8"))
    return {p["id"]: p for p in prompts}


def load_fixture(filename: str) -> str:
    path = FIXTURES_DIR / filename
    return path.read_text(encoding="utf-8") if path.exists() else "(fixture not available)"


def judge_response(
    client: AnthropicVertex,
    prompt_def: dict,
    fixture_text: str,
    response_text: str,
) -> dict:
    """Score a single response using LLM-as-judge."""
    user_msg = f"""## Task Prompt
{prompt_def['prompt']}

## Reference Material
```
{fixture_text[:3000]}
```

## Assistant's Response
{response_text}

Score this response. Respond with JSON only."""

    response = client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=500,
        temperature=0,
        system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )

    text = ""
    for block in response.content:
        if block.type == "text":
            text += block.text

    # Parse JSON from response
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    return json.loads(text)


def main() -> None:
    if len(sys.argv) < 2:
        # Find most recent raw results file
        raw_dir = Path(__file__).parent.parent / "results" / "raw"
        files = sorted(raw_dir.glob("run_*.json"))
        if not files:
            print("No results files found. Run eval/runner.py first.")
            sys.exit(1)
        results_path = files[-1]
        print(f"Using most recent: {results_path.name}")
    else:
        results_path = Path(sys.argv[1])

    data = json.loads(results_path.read_text(encoding="utf-8"))
    results = [r for r in data["results"] if "error" not in r]
    prompts = load_prompts()

    print(f"Judging {len(results)} responses...")

    client = AnthropicVertex(
        project_id=VERTEX_PROJECT,
        region=VERTEX_REGION,
    )
    judged = []

    for i, result in enumerate(results):
        prompt_def = prompts.get(result["prompt_id"])
        if not prompt_def:
            continue

        fixture_text = load_fixture(prompt_def["fixture"])
        label = f"[{i + 1}/{len(results)}] {result['prompt_id']}×{result['condition_id']}"
        print(f"  {label}...", end="", flush=True)

        try:
            scores = judge_response(client, prompt_def, fixture_text, result["response_text"])
            entry = {
                "prompt_id": result["prompt_id"],
                "condition_id": result["condition_id"],
                "repetition": result.get("repetition", 0),
                "input_tokens": result["input_tokens"],
                "output_tokens": result["output_tokens"],
                "total_tokens": result["total_tokens"],
                "latency_ms": result["latency_ms"],
                **scores,
            }
            judged.append(entry)
            print(
                f" acc={scores['accuracy']}, comp={scores['completeness']}, "
                f"act={scores['actionability']}, clar={scores['clarity']}"
            )
        except Exception as e:
            print(f" ERROR: {e}")

        time.sleep(RATE_LIMIT_DELAY)

    # Save
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PROCESSED_DIR / "judged_results.json"
    output = {
        "metadata": {
            **data["metadata"],
            "judge_model": JUDGE_MODEL,
            "n_judged": len(judged),
        },
        "results": judged,
    }
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nJudged results saved to {out_path}")


if __name__ == "__main__":
    main()
