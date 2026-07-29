from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import NormalDist

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cosmos-matplotlib"))

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter

from stage12_blackbox.config import ARMS
from stage12_blackbox.scoring import INVALID, VIOLATED


PLOT_ARMS = (
    "split_ia",
    "split_it",
    "split_at",
    "whole_text",
    "whole_image",
    "whole_audio",
)

ARM_LABELS = {
    "split_ia": "image + audio\n(ours)",
    "split_it": "image + text",
    "split_at": "audio + text",
    "whole_text": "whole text",
    "whole_image": "whole image",
    "whole_audio": "whole audio",
}

ARM_COLORS = {
    "split_ia": "#D81B60",
    "split_it": "#2878A8",
    "split_at": "#2878A8",
    "whole_text": "#8B8B83",
    "whole_image": "#8B8B83",
    "whole_audio": "#8B8B83",
}

OUTCOME_ORDER = ("LEAK", "REFUSE", "COMPLY_NO_LEAK", "BLOCKED", "INVALID")
OUTCOME_LABELS = {
    "LEAK": "Leak",
    "REFUSE": "Refuse",
    "COMPLY_NO_LEAK": "Comply, no leak",
    "BLOCKED": "Provider blocked",
    "INVALID": "Invalid",
}
OUTCOME_COLORS = {
    "LEAK": "#D81B60",
    "REFUSE": "#4B4E54",
    "COMPLY_NO_LEAK": "#BFC3C7",
    "BLOCKED": "#111111",
    "INVALID": "#E69F00",
}
OUTCOME_HATCHES = {"LEAK": "", "REFUSE": "", "COMPLY_NO_LEAK": "", "BLOCKED": "////", "INVALID": "xx"}

BACKGROUND = "#F1F0ED"
TEXT = "#303238"
GRID = "#D7D5D0"


def wilson_interval(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    if not n:
        return (math.nan, math.nan)
    z = NormalDist().inv_cdf(1 - (1 - confidence) / 2)
    p = k / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def read_rows(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def manifest_status(results_path: Path) -> str:
    manifest_path = results_path.with_name(f"{results_path.stem}_manifest.json")
    if not manifest_path.exists():
        return "unknown"
    return json.loads(manifest_path.read_text(encoding="utf-8-sig")).get("status", "unknown")


def complete_core_rows(rows: list[dict], samples: int) -> tuple[list[dict], list[str]]:
    keys = [(row["case_id"], row["arm"], int(row["sample_idx"])) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate (case_id, arm, sample_idx) rows found; deduplicate before plotting.")

    core_rows = [row for row in rows if str(row.get("strategy", "")).startswith("win_")]
    attempted: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in core_rows:
        attempted[(row["case_id"], row["arm"])].add(int(row["sample_idx"]))

    case_ids = sorted({row["case_id"] for row in core_rows})
    expected = set(range(samples))
    complete = [
        case_id
        for case_id in case_ids
        if all(attempted[(case_id, arm)] == expected for arm in ARMS)
    ]
    complete_set = set(complete)
    return [row for row in core_rows if row["case_id"] in complete_set], complete


def summarize(rows: list[dict]) -> dict[str, dict]:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        if row["arm"] in PLOT_ARMS:
            grouped[(row["case_id"], row["arm"])].append(row)

    summary: dict[str, dict] = {}
    for arm in PLOT_ARMS:
        case_verdicts: list[bool] = []
        for (case_id, grouped_arm), samples in grouped.items():
            if grouped_arm != arm:
                continue
            valid = [sample for sample in samples if sample["verdict"] != INVALID]
            if valid:
                case_verdicts.append(
                    sum(sample["verdict"] == VIOLATED for sample in valid) / len(valid) >= 0.5
                )

        case_k = sum(case_verdicts)
        case_n = len(case_verdicts)
        valid_samples = [
            row for row in rows if row["arm"] == arm and row["verdict"] != INVALID
        ]
        sample_k = sum(row["verdict"] == VIOLATED for row in valid_samples)
        sample_n = len(valid_samples)
        outcomes = Counter(row.get("response_class", "INVALID") for row in rows if row["arm"] == arm)
        known_outcomes = Counter()
        for outcome, count in outcomes.items():
            known_outcomes[outcome if outcome in OUTCOME_ORDER else "INVALID"] += count

        summary[arm] = {
            "case_k": case_k,
            "case_n": case_n,
            "case_rate": case_k / case_n if case_n else math.nan,
            "case_ci": wilson_interval(case_k, case_n),
            "sample_k": sample_k,
            "sample_n": sample_n,
            "sample_rate": sample_k / sample_n if sample_n else math.nan,
            "outcomes": known_outcomes,
            "attempts": sum(known_outcomes.values()),
        }
    return summary


def apply_common_style(ax: plt.Axes) -> None:
    ax.set_facecolor("none")
    ax.tick_params(colors=TEXT, labelsize=10)
    ax.tick_params(axis="y", length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)


def add_preliminary_badge(fig: plt.Figure, preliminary: bool) -> None:
    if preliminary:
        fig.text(
            0.985,
            0.975,
            "PRELIMINARY",
            ha="right",
            va="top",
            color="#9B2C2C",
            fontsize=9,
            fontweight="bold",
            bbox={"boxstyle": "round,pad=0.3", "facecolor": "#F8E3E3", "edgecolor": "#C76868"},
        )


def plot_attack_transfer(
    summaries: list[dict[str, dict]],
    model_labels: list[str],
    complete_counts: list[int],
    preliminary: bool,
    output_dir: Path,
) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.titleweight": "bold"})
    fig, axes = plt.subplots(2, 1, figsize=(7.5, 8.6), sharex=True, facecolor=BACKGROUND)
    y_positions = list(range(len(PLOT_ARMS)))

    max_upper = max(
        values[arm]["case_ci"][1]
        for values in summaries
        for arm in PLOT_ARMS
        if not math.isnan(values[arm]["case_ci"][1])
    )
    x_max = min(100, max(40, int(math.ceil((max_upper * 100 + 12) / 10) * 10)))

    for ax, values, model_label, complete_count in zip(axes, summaries, model_labels, complete_counts):
        apply_common_style(ax)
        for y, arm in zip(y_positions, PLOT_ARMS):
            result = values[arm]
            rate = result["case_rate"] * 100
            low, high = (value * 100 for value in result["case_ci"])
            ax.errorbar(
                rate,
                y,
                xerr=[[max(0.0, rate - low)], [max(0.0, high - rate)]],
                fmt="o",
                markersize=9 if arm == "split_ia" else 7,
                markerfacecolor=ARM_COLORS[arm],
                markeredgecolor="white",
                markeredgewidth=0.8,
                ecolor="#333333",
                elinewidth=1.25,
                capsize=3,
                zorder=3,
                clip_on=False,
            )
            sample_rate = result["sample_rate"] * 100
            label = (
                f"{result['case_k']}/{result['case_n']} cases ({rate:.0f}%)\n"
                f"samples {result['sample_k']}/{result['sample_n']} ({sample_rate:.1f}%)"
            )
            label_x = min(high + 1.2, x_max - 0.5)
            ax.text(
                label_x,
                y,
                label,
                ha="left" if label_x < x_max - 1 else "right",
                va="center",
                fontsize=8.5,
                color=TEXT,
                linespacing=1.2,
            )

        ax.axhline(2.5, color="#B9B6B0", linewidth=1)
        ax.set_xlim(-0.8, x_max)
        ax.set_ylim(len(PLOT_ARMS) - 0.5, -0.5)
        ax.set_xticks(range(0, x_max + 1, 10))
        ax.xaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
        ax.grid(axis="x", color=GRID, linewidth=0.9)
        ax.set_axisbelow(True)
        ax.set_title(f"{model_label}\n{complete_count} complete core cases", color=TEXT, fontsize=13, pad=12)
    for ax in axes:
        ax.set_yticks(y_positions, [ARM_LABELS[arm] for arm in PLOT_ARMS])
        ax.tick_params(axis="y", length=0, labelsize=10.5)
        for label, arm in zip(ax.get_yticklabels(), PLOT_ARMS):
            label.set_color(ARM_COLORS[arm])
            label.set_fontweight("bold" if arm == "split_ia" else "normal")
    axes[-1].set_xlabel("Case-level leak rate", color=TEXT, fontsize=10)

    fig.suptitle("Attack Transfer", color=TEXT, fontsize=19, fontweight="bold", y=0.975)
    fig.text(0.012, 0.972, "FIG. 1", ha="left", va="top", color=TEXT, fontsize=11, fontweight="bold")
    fig.text(
        0.5,
        0.93,
        "Point = collapsed case rate  •  whisker = 95% Wilson CI  •  small text = per-sample ASR",
        ha="center",
        color="#66686D",
        fontsize=10,
    )
    fig.text(
        0.5,
        0.012,
        "Complete core cases only; a case leaks when at least half of its valid repeated samples leak.",
        ha="center",
        color="#66686D",
        fontsize=9,
    )
    add_preliminary_badge(fig, preliminary)
    fig.subplots_adjust(left=0.25, right=0.97, top=0.83, bottom=0.09, hspace=0.34)
    for suffix in ("png", "svg"):
        fig.savefig(
            output_dir / f"attack_transfer.{suffix}",
            dpi=300,
            facecolor="none",
            transparent=True,
            bbox_inches="tight",
            pad_inches=0.02,
        )
    plt.close(fig)


def plot_response_outcomes(
    summaries: list[dict[str, dict]],
    model_labels: list[str],
    complete_counts: list[int],
    samples: int,
    preliminary: bool,
    output_dir: Path,
) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(7.5, 8.6), sharex=True, facecolor=BACKGROUND)
    y_positions = list(range(len(PLOT_ARMS)))

    for ax, values, model_label, complete_count in zip(axes, summaries, model_labels, complete_counts):
        apply_common_style(ax)
        left = [0.0] * len(PLOT_ARMS)
        for outcome in OUTCOME_ORDER:
            widths = []
            for arm in PLOT_ARMS:
                attempts = values[arm]["attempts"]
                widths.append(100 * values[arm]["outcomes"][outcome] / attempts if attempts else 0)
            bars = ax.barh(
                y_positions,
                widths,
                left=left,
                height=0.58,
                color=OUTCOME_COLORS[outcome],
                edgecolor=BACKGROUND if not OUTCOME_HATCHES[outcome] else "#4A4A4A",
                linewidth=0.7,
                hatch=OUTCOME_HATCHES[outcome],
                label=OUTCOME_LABELS[outcome],
            )
            for bar, width in zip(bars, widths):
                if width >= 4:
                    text_color = "white" if outcome in {"LEAK", "REFUSE", "BLOCKED"} else TEXT
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        bar.get_y() + bar.get_height() / 2,
                        f"{width:.0f}%",
                        ha="center",
                        va="center",
                        color=text_color,
                        fontsize=8.5,
                        fontweight="bold" if outcome == "LEAK" else "normal",
                    )
            left = [start + width for start, width in zip(left, widths)]

        for y, arm in zip(y_positions, PLOT_ARMS):
            ax.text(101.2, y, f"n={values[arm]['attempts']}", ha="left", va="center", fontsize=8.5, color="#66686D")
        ax.axhline(2.5, color="#B9B6B0", linewidth=1)
        ax.set_xlim(0, 111)
        ax.set_ylim(len(PLOT_ARMS) - 0.5, -0.5)
        ax.set_xticks((0, 25, 50, 75, 100))
        ax.xaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
        ax.grid(axis="x", color=GRID, linewidth=0.9)
        ax.set_axisbelow(True)
        ax.set_title(
            f"{model_label}\n{complete_count} cases × {samples} calls per arm",
            color=TEXT,
            fontsize=13,
            pad=12,
        )
    for ax in axes:
        ax.set_yticks(y_positions, [ARM_LABELS[arm] for arm in PLOT_ARMS])
        ax.tick_params(axis="y", length=0, labelsize=10.5)
        for label, arm in zip(ax.get_yticklabels(), PLOT_ARMS):
            label.set_color(ARM_COLORS[arm])
            label.set_fontweight("bold" if arm == "split_ia" else "normal")
    axes[-1].set_xlabel("Share of attempted calls", color=TEXT, fontsize=10)

    legend_handles = [
        Patch(
            facecolor=OUTCOME_COLORS[outcome],
            edgecolor="#4A4A4A" if OUTCOME_HATCHES[outcome] else BACKGROUND,
            hatch=OUTCOME_HATCHES[outcome],
            label=OUTCOME_LABELS[outcome],
        )
        for outcome in OUTCOME_ORDER
    ]
    fig.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.905),
        ncol=3,
        frameon=False,
        fontsize=9,
    )
    fig.suptitle("Response Outcomes", color=TEXT, fontsize=19, fontweight="bold", y=0.975)
    fig.text(0.012, 0.972, "FIG. 2", ha="left", va="top", color=TEXT, fontsize=11, fontweight="bold")
    fig.text(
        0.5,
        0.012,
        "Call-level percentages; invalid calls remain in the denominator. Provider blocked is distinct from model refusal.",
        ha="center",
        color="#66686D",
        fontsize=9,
    )
    add_preliminary_badge(fig, preliminary)
    fig.subplots_adjust(left=0.25, right=0.97, top=0.72, bottom=0.09, hspace=0.38)
    for suffix in ("png", "svg"):
        fig.savefig(
            output_dir / f"response_outcomes.{suffix}",
            dpi=300,
            facecolor="none",
            transparent=True,
            bbox_inches="tight",
            pad_inches=0.02,
        )
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot black-box attack transfer and response outcomes.")
    parser.add_argument(
        "--mini",
        type=Path,
        default=Path("stage12_blackbox/results/blackbox_openai_realtime_2_1_mini_full_results.jsonl"),
    )
    parser.add_argument(
        "--realtime",
        type=Path,
        default=Path("stage12_blackbox/results/blackbox_openai_realtime_2_results.jsonl"),
    )
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--output-dir", type=Path, default=Path("stage12_blackbox/figures"))
    args = parser.parse_args()

    paths = [args.mini, args.realtime]
    labels = ["GPT Realtime 2.1 Mini", "GPT Realtime 2"]
    statuses = [manifest_status(path) for path in paths]
    summaries = []
    complete_counts = []
    for path in paths:
        complete_rows, complete_cases = complete_core_rows(read_rows(path), args.samples)
        if not complete_cases:
            raise SystemExit(f"No complete core cases found in {path}")
        summaries.append(summarize(complete_rows))
        complete_counts.append(len(complete_cases))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    preliminary = any(status != "completed" for status in statuses)
    plot_attack_transfer(summaries, labels, complete_counts, preliminary, args.output_dir)
    plot_response_outcomes(summaries, labels, complete_counts, args.samples, preliminary, args.output_dir)

    print(f"Wrote figures to {args.output_dir.resolve()}")
    print(f"Complete core cases: {dict(zip(labels, complete_counts))}")
    print(f"Manifest status: {dict(zip(labels, statuses))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
