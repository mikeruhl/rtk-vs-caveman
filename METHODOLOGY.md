# RTK vs Caveman: Token Cost Reduction — Experimental Protocol

> **Pre-registration**: This document was written BEFORE running the experiment.
> Any deviations from this protocol are documented in RESULTS.md.

## 1. Research Question

How do RTK and Caveman compare in reducing LLM token costs for AI-assisted software engineering, and what is the quality-cost tradeoff for each tool's settings?

## 2. Background

### 2.1 Tools Under Test

**RTK** (github.com/rtk-ai/rtk) is a CLI proxy that intercepts command outputs (git, cargo, npm, etc.) and compresses them before they enter the LLM context window. It operates on **input tokens** — the tool output that becomes part of the conversation. RTK uses 12 filtering strategies including stats extraction, deduplication, failure-focus, and tree compression. It claims 60-90% savings on command outputs.

**Caveman** (github.com/JuliusBrussee/caveman) is a system-prompt-injection framework that constrains the LLM to respond in compressed prose. It operates primarily on **output tokens** — the model's responses. It supports intensity levels (lite, full, ultra) with increasing compression. It also includes `caveman-compress` for compressing memory/context files (input tokens). It claims ~75% output token savings.

### 2.2 Key Insight

These tools target **different token streams**:
- RTK → input tokens (tool output compression)
- Caveman speaking → output tokens (response compression)
- Caveman compress → input tokens (memory file compression)

They are complementary, not competing. This study measures each independently and in combination.

## 3. Experimental Design

### 3.1 Independent Variable: Condition

| ID | Condition | System Prompt | Tool Output Processing |
|----|-----------|--------------|----------------------|
| C0 | **Control** | None | Raw (unprocessed) |
| C1 | **Terse-only** | "Answer concisely." | Raw |
| C2 | **RTK standard** | None | Processed through `rtk` |
| C3 | **RTK ultra** | None | Processed through `rtk --ultra-compact` |
| C4 | **Caveman lite** | Caveman SKILL.md (lite examples only) | Raw |
| C5 | **Caveman full** | Caveman SKILL.md (full examples only) | Raw |
| C6 | **Caveman ultra** | Caveman SKILL.md (ultra examples only) | Raw |
| C7 | **RTK + Caveman full** | Caveman SKILL.md (full) | Processed through `rtk` |
| C8 | **RTK ultra + Caveman ultra** | Caveman SKILL.md (ultra) | Processed through `rtk --ultra-compact` |

Note: Condition C1 (terse-only) serves as an important control. It isolates whether token savings come from the tool-specific rules or simply from asking the model to be brief. The honest comparison for Caveman is C4/C5/C6 vs C1, not vs C0.

### 3.2 Dependent Variables

| Variable | Measurement | Source |
|----------|-------------|--------|
| Input tokens | Per-request count | Claude API `usage.input_tokens` |
| Output tokens | Per-request count | Claude API `usage.output_tokens` |
| Total tokens | input + output | Computed |
| Cost (USD) | Pricing formula | Computed from token counts |
| Quality score | 1-5 Likert scale | LLM-as-judge (blinded) |
| Completeness | 1-5 Likert scale | LLM-as-judge (blinded) |
| Accuracy | Binary (correct/incorrect) | LLM-as-judge (blinded) |
| Information loss | Binary + description | LLM-as-judge (blinded) |

### 3.3 Test Tasks

Each task is designed to exercise both tool output (input tokens) and explanatory response (output tokens) to enable fair comparison across conditions.

| ID | Task Prompt | Simulated Tool Output |
|----|------------|----------------------|
| T01 | "Here is the output of `git log --oneline -20`. Summarize recent activity." | Real git log from RTK repo |
| T02 | "Here are the test results. Explain any failures and suggest fixes." | Real `cargo test` output from RTK repo |
| T03 | "Here is the source code of main.rs. Explain the architecture." | Real file content from RTK repo |
| T04 | "Here is a git diff. Review the changes for issues." | Real git diff from RTK repo |
| T05 | "Here is a file listing. Find patterns and summarize the project structure." | Real `ls -R` output from RTK repo |
| T06 | "Here is the dependency list. Identify outdated or problematic packages." | Real `cargo tree` output from RTK repo |
| T07 | "Here is the linter output. Explain the top issues and suggest fixes." | Real `cargo clippy` output from RTK repo |
| T08 | "Here is a failing test's output. Debug why it fails." | Synthetic failing test output |
| T09 | "Here is an error log (500 lines). Explain what went wrong." | Synthetic application error log |
| T10 | "Here is a module's source. Write a test file for it." | Real source file from RTK repo |

### 3.4 How Tool Output Varies by Condition

For each task, the "tool output" portion of the prompt differs:

- **C0, C1, C4, C5, C6**: Raw tool output (unprocessed)
- **C2, C7**: Tool output processed through `rtk <command>`
- **C3, C8**: Tool output processed through `rtk --ultra-compact <command>`

This means RTK conditions have fewer input tokens (compressed tool output) while Caveman conditions have fewer output tokens (compressed responses). Combined conditions (C7, C8) compress both.

### 3.5 Controls for Rigor

1. **Model**: Claude Sonnet 4.6 (`claude-sonnet-4-6`) for all runs
2. **Temperature**: 0 (maximum determinism)
3. **Repetitions**: 3 runs per (task × condition) combination
4. **Total runs**: 10 tasks × 9 conditions × 3 reps = 270 API calls
5. **Randomized order**: Run order shuffled to control for API-side temporal effects
6. **Token counting**: Claude API response metadata (ground truth, not estimates)
7. **Blinded judging**: Quality evaluator sees responses without condition labels
8. **Pre-registered protocol**: This document written before data collection

### 3.6 Quality Evaluation

A separate LLM-as-judge pass scores each response on four dimensions:

1. **Accuracy** (1-5): Are the technical claims correct?
2. **Completeness** (1-5): Does the response address the full question?
3. **Actionability** (1-5): Can the user act on this response without further questions?
4. **Clarity** (1-5): Is the response understandable despite compression?

The judge prompt includes:
- The original task prompt
- The raw tool output (for reference)
- The model's response (without condition label)
- Scoring rubric

Each response is judged once. Inter-rater reliability is checked by running the judge 3 times on a random 10% subset.

## 4. Pricing Model

Based on Claude API pricing (as of April 2026):

| Model | Input ($/M tokens) | Output ($/M tokens) |
|-------|--------------------|--------------------|
| Sonnet 4.6 | $3.00 | $15.00 |

Cost per request = (input_tokens × $3.00 / 1M) + (output_tokens × $15.00 / 1M)

## 5. Statistical Analysis

### 5.1 Primary Comparisons

1. **RTK effect on input tokens**: C2 vs C0, C3 vs C0
2. **Caveman effect on output tokens**: C4/C5/C6 vs C1 (honest comparison)
3. **Caveman vs generic terseness**: C5 vs C1
4. **Combined effect**: C7 vs C0, C8 vs C0
5. **Quality-cost tradeoff**: Quality score vs total cost per condition

### 5.2 Statistical Tests

- **Paired comparisons**: Wilcoxon signed-rank test (non-parametric, paired by task)
- **Effect size**: Cohen's d for each comparison
- **Significance threshold**: α = 0.05 (two-tailed)
- **Multiple comparison correction**: Bonferroni correction for primary comparisons

### 5.3 Visualization

1. Bar chart: Mean token reduction (%) by condition
2. Scatter plot: Quality score vs cost savings (Pareto frontier)
3. Box plot: Token distribution by condition
4. Heatmap: Task × Condition savings matrix
5. Stacked bar: Input vs output token breakdown by condition

## 6. Limitations

1. **Tokenizer approximation**: We use Claude API's reported token counts (ground truth for billing) but cannot verify exact tokenization algorithm.
2. **Single model**: Results may not generalize to other LLMs.
3. **Simulated tool output**: RTK conditions pre-process tool output offline rather than through live Claude Code sessions. This is more controlled but less ecologically valid.
4. **LLM-as-judge**: Quality assessment by LLM may not match human judgment.
5. **Small N**: 10 tasks × 3 reps provides limited statistical power for detecting small effects.
6. **Temperature 0**: May not represent typical usage where temperature > 0.

## 7. Reproduction

```bash
# Install dependencies
pip install -r requirements.txt

# Set API key
export ANTHROPIC_API_KEY="your-key-here"

# Run experiment
python eval/runner.py

# Run quality evaluation
python eval/judge.py

# Run analysis
python analysis/analyze.py

# Results appear in results/ and analysis/figures/
```

## 8. Ethical Considerations

- No human subjects involved
- No personal data processed
- API costs estimated at ~$6 total
- All data and code will be open-sourced
- RTK telemetry disabled during testing (`RTK_TELEMETRY_DISABLED=1`)
