"""
Statistical analysis and visualization for RTK vs Caveman evaluation.

Reads judged results from results/processed/judged_results.json,
performs statistical tests, generates figures, and outputs summary tables.

Usage:
    python analysis/analyze.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats

PROJECT_ROOT = Path(__file__).parent.parent
PROCESSED_DIR = PROJECT_ROOT / "results" / "processed"
FIGURES_DIR = Path(__file__).parent / "figures"
TABLES_DIR = Path(__file__).parent / "tables"

# Pricing (USD per million tokens)
PRICING = {
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
}


def load_data() -> pd.DataFrame:
    path = PROCESSED_DIR / "judged_results.json"
    if not path.exists():
        print(f"No judged results at {path}. Run eval/judge.py first.")
        sys.exit(1)
    data = json.loads(path.read_text(encoding="utf-8"))
    df = pd.DataFrame(data["results"])
    # Compute cost
    model_pricing = PRICING.get(data["metadata"].get("model", "claude-sonnet-4-6"), PRICING["claude-sonnet-4-6"])
    df["cost_usd"] = (
        df["input_tokens"] * model_pricing["input"] / 1_000_000
        + df["output_tokens"] * model_pricing["output"] / 1_000_000
    )
    # Ensure numeric types (judge returns ints but JSON parsing may produce objects)
    for col in ["input_tokens", "output_tokens", "total_tokens", "latency_ms",
                "accuracy", "completeness", "actionability", "clarity"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    # Drop non-numeric columns that would break aggregation
    df = df.drop(columns=["notes"], errors="ignore")
    df["quality_avg"] = df[["accuracy", "completeness", "actionability", "clarity"]].mean(axis=1)
    return df


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate metrics by condition."""
    agg = df.groupby("condition_id").agg(
        input_tokens_mean=("input_tokens", "mean"),
        input_tokens_std=("input_tokens", "std"),
        output_tokens_mean=("output_tokens", "mean"),
        output_tokens_std=("output_tokens", "std"),
        total_tokens_mean=("total_tokens", "mean"),
        cost_mean=("cost_usd", "mean"),
        quality_mean=("quality_avg", "mean"),
        quality_std=("quality_avg", "std"),
        accuracy_mean=("accuracy", "mean"),
        completeness_mean=("completeness", "mean"),
        actionability_mean=("actionability", "mean"),
        clarity_mean=("clarity", "mean"),
        latency_mean=("latency_ms", "mean"),
        n=("prompt_id", "count"),
    ).round(2)
    return agg


def compute_savings(df: pd.DataFrame, baseline_id: str = "C0") -> pd.DataFrame:
    """Compute % savings relative to control for each condition."""
    baseline = df[df["condition_id"] == baseline_id]
    bl_input = baseline["input_tokens"].mean()
    bl_output = baseline["output_tokens"].mean()
    bl_total = baseline["total_tokens"].mean()
    bl_cost = baseline["cost_usd"].mean()

    rows = []
    for cid in sorted(df["condition_id"].unique()):
        subset = df[df["condition_id"] == cid]
        rows.append({
            "condition": cid,
            "input_savings_pct": (1 - subset["input_tokens"].mean() / bl_input) * 100,
            "output_savings_pct": (1 - subset["output_tokens"].mean() / bl_output) * 100,
            "total_savings_pct": (1 - subset["total_tokens"].mean() / bl_total) * 100,
            "cost_savings_pct": (1 - subset["cost_usd"].mean() / bl_cost) * 100,
            "quality_delta": subset["quality_avg"].mean() - baseline["quality_avg"].mean(),
        })
    return pd.DataFrame(rows).round(2)


def paired_tests(df: pd.DataFrame) -> list[dict]:
    """Run Wilcoxon signed-rank tests for key comparisons."""
    comparisons = [
        ("C2", "C0", "RTK standard vs Control"),
        ("C3", "C0", "RTK ultra vs Control"),
        ("C5", "C1", "Caveman full vs Terse-only (honest delta)"),
        ("C6", "C1", "Caveman ultra vs Terse-only"),
        ("C4", "C1", "Caveman lite vs Terse-only"),
        ("C7", "C0", "RTK+Caveman full vs Control"),
        ("C8", "C0", "RTK ultra+Caveman ultra vs Control"),
    ]

    results = []
    for cond_a, cond_b, label in comparisons:
        a = df[df["condition_id"] == cond_a]
        b = df[df["condition_id"] == cond_b]

        # Match by prompt_id, take mean across reps
        a_by_prompt = a.groupby("prompt_id")["total_tokens"].mean()
        b_by_prompt = b.groupby("prompt_id")["total_tokens"].mean()
        common = a_by_prompt.index.intersection(b_by_prompt.index)

        if len(common) < 3:
            results.append({"comparison": label, "n": len(common), "note": "insufficient data"})
            continue

        a_vals = a_by_prompt[common].values
        b_vals = b_by_prompt[common].values
        diff = b_vals - a_vals

        try:
            stat, p_value = stats.wilcoxon(diff, alternative="two-sided")
            cohens_d = np.mean(diff) / np.std(diff, ddof=1) if np.std(diff, ddof=1) > 0 else 0
            results.append({
                "comparison": label,
                "n": len(common),
                "mean_diff_tokens": round(float(np.mean(diff)), 1),
                "wilcoxon_stat": round(float(stat), 2),
                "p_value": round(float(p_value), 4),
                "cohens_d": round(float(cohens_d), 2),
                "significant": p_value < 0.05,
            })
        except Exception as e:
            results.append({"comparison": label, "n": len(common), "error": str(e)})

    # Bonferroni correction
    p_values = [r.get("p_value", 1.0) for r in results if "p_value" in r]
    n_tests = len(p_values)
    for r in results:
        if "p_value" in r:
            r["p_bonferroni"] = round(min(r["p_value"] * n_tests, 1.0), 4)
            r["significant_corrected"] = r["p_bonferroni"] < 0.05

    return results


# ── Figures ──


def plot_token_bars(df: pd.DataFrame) -> None:
    """Bar chart: mean input/output tokens by condition."""
    fig, ax = plt.subplots(figsize=(12, 6))
    agg = df.groupby("condition_id").agg(
        input_mean=("input_tokens", "mean"),
        output_mean=("output_tokens", "mean"),
    )
    agg = agg.sort_index()

    x = np.arange(len(agg))
    width = 0.35
    ax.bar(x - width / 2, agg["input_mean"], width, label="Input tokens", color="#2196F3")
    ax.bar(x + width / 2, agg["output_mean"], width, label="Output tokens", color="#FF9800")

    ax.set_xlabel("Condition")
    ax.set_ylabel("Mean tokens per request")
    ax.set_title("Token Usage by Condition")
    ax.set_xticks(x)
    ax.set_xticklabels(agg.index, rotation=45, ha="right")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "token_bars.png", dpi=150)
    plt.close(fig)


def plot_quality_vs_savings(df: pd.DataFrame) -> None:
    """Scatter: quality score vs total token savings."""
    savings = compute_savings(df)
    agg = df.groupby("condition_id")["quality_avg"].mean().reset_index()
    merged = savings.merge(agg, left_on="condition", right_on="condition_id")

    fig, ax = plt.subplots(figsize=(10, 7))
    scatter = ax.scatter(
        merged["total_savings_pct"],
        merged["quality_avg"],
        s=120,
        c=range(len(merged)),
        cmap="tab10",
        edgecolors="black",
        linewidth=0.5,
        zorder=5,
    )
    for _, row in merged.iterrows():
        ax.annotate(
            row["condition"],
            (row["total_savings_pct"], row["quality_avg"]),
            textcoords="offset points",
            xytext=(8, 4),
            fontsize=9,
        )
    ax.set_xlabel("Total Token Savings vs Control (%)")
    ax.set_ylabel("Mean Quality Score (1-5)")
    ax.set_title("Quality-Cost Tradeoff: Pareto Frontier")
    ax.axhline(y=3.0, color="gray", linestyle="--", alpha=0.3, label="Minimum acceptable quality")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "quality_vs_savings.png", dpi=150)
    plt.close(fig)


def plot_heatmap(df: pd.DataFrame) -> None:
    """Heatmap: task × condition savings matrix."""
    baseline = df[df["condition_id"] == "C0"].groupby("prompt_id")["total_tokens"].mean()

    pivot_data = []
    for cid in sorted(df["condition_id"].unique()):
        subset = df[df["condition_id"] == cid].groupby("prompt_id")["total_tokens"].mean()
        for pid in baseline.index:
            if pid in subset.index:
                savings = (1 - subset[pid] / baseline[pid]) * 100
                pivot_data.append({"prompt": pid, "condition": cid, "savings_pct": savings})

    pivot_df = pd.DataFrame(pivot_data)
    if pivot_df.empty:
        return
    matrix = pivot_df.pivot(index="prompt", columns="condition", values="savings_pct")

    fig, ax = plt.subplots(figsize=(12, 8))
    sns.heatmap(
        matrix,
        annot=True,
        fmt=".0f",
        cmap="RdYlGn",
        center=0,
        ax=ax,
        cbar_kws={"label": "Token Savings (%)"},
    )
    ax.set_title("Token Savings (%) by Task × Condition")
    ax.set_ylabel("Task")
    ax.set_xlabel("Condition")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "savings_heatmap.png", dpi=150)
    plt.close(fig)


def plot_boxplots(df: pd.DataFrame) -> None:
    """Box plots of total tokens by condition."""
    fig, ax = plt.subplots(figsize=(12, 6))
    order = sorted(df["condition_id"].unique())
    sns.boxplot(data=df, x="condition_id", y="total_tokens", order=order, ax=ax)
    ax.set_xlabel("Condition")
    ax.set_ylabel("Total tokens per request")
    ax.set_title("Token Distribution by Condition")
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "token_boxplots.png", dpi=150)
    plt.close(fig)


def main() -> None:
    df = load_data()
    print(f"Loaded {len(df)} results across {df['condition_id'].nunique()} conditions")

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)

    # Summary table
    summary = summary_table(df)
    print("\n=== Summary by Condition ===")
    print(summary.to_string())
    summary.to_csv(TABLES_DIR / "summary.csv")

    # Savings table
    savings = compute_savings(df)
    print("\n=== Token Savings vs Control ===")
    print(savings.to_string(index=False))
    savings.to_csv(TABLES_DIR / "savings.csv", index=False)

    # Statistical tests
    test_results = paired_tests(df)
    print("\n=== Statistical Tests (Wilcoxon Signed-Rank) ===")
    for r in test_results:
        sig = "***" if r.get("significant_corrected") else ("*" if r.get("significant") else "")
        print(f"  {r['comparison']}: p={r.get('p_value', 'N/A')}, d={r.get('cohens_d', 'N/A')} {sig}")

    tests_path = TABLES_DIR / "statistical_tests.json"
    tests_path.write_text(json.dumps(test_results, indent=2, default=str), encoding="utf-8")

    # Figures
    print("\nGenerating figures...")
    plot_token_bars(df)
    print("  token_bars.png")
    plot_quality_vs_savings(df)
    print("  quality_vs_savings.png")
    plot_heatmap(df)
    print("  savings_heatmap.png")
    plot_boxplots(df)
    print("  token_boxplots.png")

    # Generate markdown summary
    generate_results_md(df, savings, test_results)
    print("\nDone. See analysis/figures/ and analysis/tables/")


def generate_results_md(df: pd.DataFrame, savings: pd.DataFrame, tests: list[dict]) -> None:
    """Generate RESULTS.md from analysis data."""
    summary = summary_table(df)
    meta = json.loads((PROCESSED_DIR / "judged_results.json").read_text(encoding="utf-8"))["metadata"]

    md = []
    md.append("# RTK vs Caveman: Token Cost Reduction — Results")
    md.append("")
    md.append(f"> Generated: {meta.get('generated_at', 'unknown')}")
    md.append(f"> Model: {meta.get('model', 'unknown')}")
    md.append(f"> Prompts: {meta.get('n_prompts', '?')}, Conditions: {meta.get('n_conditions', '?')}")
    md.append(f"> Repetitions: {meta.get('repetitions', '?')}")
    md.append("")
    md.append("## 1. Methodology")
    md.append("")
    md.append("See [METHODOLOGY.md](METHODOLOGY.md) for the full experimental protocol.")
    md.append("")
    md.append("## 2. Setup")
    md.append("")
    md.append("| Condition | Description |")
    md.append("|-----------|-------------|")
    for c in meta.get("conditions", []):
        md.append(f"| **{c['id']}** ({c['name']}) | {c['description']} |")
    md.append("")
    md.append("## 3. Findings")
    md.append("")
    md.append("### 3.1 Token Usage Summary")
    md.append("")
    md.append("| Condition | Input (mean) | Output (mean) | Total (mean) | Cost (mean) | Quality (mean) |")
    md.append("|-----------|-------------|--------------|-------------|------------|---------------|")
    for cid, row in summary.iterrows():
        md.append(
            f"| **{cid}** | {row['input_tokens_mean']:.0f} | {row['output_tokens_mean']:.0f} | "
            f"{row['total_tokens_mean']:.0f} | ${row['cost_mean']:.4f} | {row['quality_mean']:.2f} |"
        )
    md.append("")
    md.append("### 3.2 Token Savings vs Control (C0)")
    md.append("")
    md.append("| Condition | Input Savings | Output Savings | Total Savings | Cost Savings | Quality Delta |")
    md.append("|-----------|--------------|---------------|--------------|-------------|--------------|")
    for _, row in savings.iterrows():
        md.append(
            f"| **{row['condition']}** | {row['input_savings_pct']:+.1f}% | "
            f"{row['output_savings_pct']:+.1f}% | {row['total_savings_pct']:+.1f}% | "
            f"{row['cost_savings_pct']:+.1f}% | {row['quality_delta']:+.2f} |"
        )
    md.append("")
    md.append("### 3.3 Statistical Significance")
    md.append("")
    md.append("| Comparison | n | Mean Diff | p-value | p (corrected) | Cohen's d | Significant? |")
    md.append("|-----------|---|-----------|---------|--------------|-----------|-------------|")
    for t in tests:
        if "p_value" in t:
            sig = "Yes" if t.get("significant_corrected") else "No"
            md.append(
                f"| {t['comparison']} | {t['n']} | {t['mean_diff_tokens']} | "
                f"{t['p_value']} | {t.get('p_bonferroni', 'N/A')} | {t['cohens_d']} | {sig} |"
            )
    md.append("")
    md.append("### 3.4 Figures")
    md.append("")
    md.append("![Token Usage by Condition](analysis/figures/token_bars.png)")
    md.append("")
    md.append("![Quality vs Savings Tradeoff](analysis/figures/quality_vs_savings.png)")
    md.append("")
    md.append("![Savings Heatmap](analysis/figures/savings_heatmap.png)")
    md.append("")
    md.append("![Token Distribution](analysis/figures/token_boxplots.png)")
    md.append("")
    md.append("## 4. Conclusions")
    md.append("")
    md.append("*(To be written after reviewing the data.)*")
    md.append("")

    results_path = PROJECT_ROOT / "RESULTS.md"
    results_path.write_text("\n".join(md), encoding="utf-8")
    print(f"  RESULTS.md generated")


if __name__ == "__main__":
    main()
