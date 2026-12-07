# make_charts.py - the four charts from the numbers in results/ (typed in below). Needs matplotlib.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import rcParams
import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "")
rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": "#c8c8c8",
                 "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666",
                 "text.color": "#191919", "axes.spines.top": False, "axes.spines.right": False})
TXT, SUB, GRID = "#191919", "#666666", "#e6e6e6"
ENG = ["Halogen 0.21 / Qwen3.8 Flash-Next", "Gufo 0.40 / Qwen3.8 Flash-Next", "Gufo 0.40 / Qwen4-35B-A3B", "Crucible 0.42 / Qwen4-35B-A3B"]
COL = ["#257de0", "#f47230", "#00b894", "#f2a600"]

def grouped(fname, title, sub, groups, data, ylabel, fmt):
    fig, ax = plt.subplots(figsize=(9, 5), dpi=160)
    n, w = len(ENG), 0.19
    for i, (e, c) in enumerate(zip(ENG, COL)):
        xs = [g + (i - (n - 1) / 2) * (w + 0.015) for g in range(len(groups))]
        bars = ax.bar(xs, data[i], w, color=c, label=e, edgecolor="white", linewidth=1)
        for x, v in zip(xs, data[i]):
            ax.text(x, v, fmt(v), ha="center", va="bottom", fontsize=8.5, color=TXT)
    ax.set_xticks(range(len(groups)), groups, color=TXT)
    ax.set_ylabel(ylabel, color=SUB)
    ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    fig.suptitle(title, x=0.06, ha="left", fontsize=13, fontweight="bold")
    ax.set_title(sub, loc="left", fontsize=9.5, color=SUB)
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2)
    fig.tight_layout(); fig.savefig(OUT + fname); plt.close(fig)

grouped("decode.png", "Decode speed, one request", "tokens/s while writing the answer (higher is better). Halogen measured on a live server, the others alone",
        ["1k prompt", "16k prompt", "64k prompt"],
        [[80.7, 60.5, 70.6], [47.8, 51.5, 52.0], [52.0, 47.9, 50.9], [81.3, 84.8, 82.6]], "tokens/s", lambda v: f"{v:.0f}")
grouped("ttft.png", "Wait for the first token, one request", "seconds until the answer starts streaming (lower is better). Halogen measured on a live server, the others alone",
        ["16k prompt (~12.7k tokens)", "64k prompt (~51k tokens)"],
        [[22.2, 61.4], [7.9, 31.7], [12.0, 48.0], [4.4, 16.3]], "seconds", lambda v: f"{v:.0f} s" if v >= 10 else f"{v:.1f} s")

def hbars(fname, title, sub, labels, vals, notes, colors, xlabel):
    fig, ax = plt.subplots(figsize=(9, 0.62 * len(labels) + 1.6), dpi=160)
    ys = list(range(len(labels)))[::-1]
    ax.barh(ys, vals, 0.6, color=colors, edgecolor="white")
    for y, v, n in zip(ys, vals, notes):
        ax.text(v + max(vals) * 0.01, y, f"{v:.1f} min   {n}", va="center", fontsize=9.5, color=TXT)
    ax.set_yticks(ys, labels, color=TXT)
    ax.set_xlim(0, max(vals) * 1.75); ax.set_xlabel(xlabel, color=SUB)
    ax.xaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    fig.suptitle(title, x=0.02, ha="left", fontsize=13, fontweight="bold")
    ax.set_title(sub, loc="left", fontsize=9.5, color=SUB)
    fig.tight_layout(); fig.savefig(OUT + fname); plt.close(fig)

hbars("research.png", "3 real agent research jobs, total time", "web search + page reads, effort medium, 15-round limit (lower is better)",
      ENG, [6.1, 10.7, 9.6, 4.0], ["3/3 finished, 52 tool calls", "2/3 finished, 65 tool calls", "3/3 finished, 48 tool calls", "3/3 finished, 41 tool calls"],
      COL, "minutes")
hbars("effort.png", "Thinking effort vs round limit, Halogen / Qwen3.8 Flash-Next",
      "4 research jobs, total time (lower is better); 'finished' = answered before the round limit",
      ["xhigh, limit 15 (engine default)", "xhigh, limit 10", "high, limit 15 (agent's setting)", "high, limit 10", "high, limit 6",
       "medium, limit 15", "medium, limit 10", "medium, limit 6"],
      [17.7, 10.0, 18.6, 11.2, 7.0, 7.5, 6.8, 7.6],
      ["0/4 finished, 113 tool calls", "0/4 finished, 78 tool calls", "0/4 finished, 116 tool calls", "0/4 finished, 83 tool calls",
       "0/4 finished, 52 tool calls", "4/4 finished, 58 tool calls", "1/4 finished, 60 tool calls", "1/4 finished, 43 tool calls"],
      ["#257de0"] * 8, "minutes")
print("ok")
