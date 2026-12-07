# Strix Halo LLM tests: engines, models, and reasoning effort for agents

*AI generated, human reviewed.*

These are the scripts and raw results behind my December 2026 tests on a Strix Halo box:
1. **Engines.** Halogen 0.21, Gufo 0.40 and Crucible 0.42, with Qwen3.8 Flash-Next and Qwen4-35B-A3B. Each was tested on speed, HumanEval+, and 3 real agent research jobs.
2. **Reasoning effort.** What `reasoning_effort` and a round limit do to an agent doing those research jobs.

Full write-up with charts: https://lost-one.com/articles/strix-halo-engine-test-2026-12/
Discussion on r/StrixHalo: https://www.reddit.com/r/StrixHalo/comments/1yelm4i/halogen_vs_gufo_vs_crucible_on_a_395_128_gb/

**Hardware:** Minisforum MS-S1 MAX: Ryzen AI Max+ 395 with Radeon 8060S (gfx1151) and 128 GB unified memory. Ubuntu 26.04, kernel 7.0, rootless podman.

## Results in short

| | Halogen 0.21 / Flash-Next | Gufo 0.40 / Flash-Next | Gufo 0.40 / Qwen4-35B-A3B | Crucible 0.42.10 / Qwen4-35B-A3B |
|:--|:-:|:-:|:-:|:-:|
| Decode, 1 request, 1k / 16k / 64k (tok/s) | 81 / 61 / 71 | 48 / 52 / 52 | 52 / 48 / 51 | **81 / 85 / 83** |
| First token at 64k prompt | 61 s | 32 s | 48 s | **16 s** |
| HumanEval+ | **92.7 %** | 91.5 % | 91.5 % | 90.2 % |
| 3 research jobs, total | 6.1 min | 10.7 min | 9.6 min | **4.0 min** |

Halogen was measured live, on my everyday server with other traffic on it. The other three ran alone. 1–2 runs per speed cell.

| Effort, round limit (Halogen / Flash-Next, 4 research jobs) | Finished on its own | Tool calls | Time |
|:--|:-:|:-:|:-:|
| xhigh, 15 (no field = Halogen's default) | 0/4 | 113 | 17.7 min |
| high, 15 | 0/4 | 116 | 18.6 min |
| high, 10 / high, 6 | 0/4 / 0/4 | 83 / 52 | 11.2 / 7.0 min |
| **medium, 15** | **4/4** | **58** | **7.5 min** |
| medium, 10 / medium, 6 | 1/4 / 1/4 | 60 / 43 | 6.8 / 7.6 min |

At high effort the model never stopped on its own at any round limit; the limit decided when it answered. High with a 6-round limit cost about the same as medium with 15, but every answer was forced.

The raw per-run data is in `results/`. Charts and the script that draws them are in `charts/`.

## Update, same evening: Gufo with the prompt cache on, and Qwen4 at Q4

A reader on r/StrixHalo runs Gufo 0.40 with Qwen4-35B-A3B **UD-Q4_K_XL** and the prompt cache on, and reported much
better numbers than my Gufo runs. My first Gufo runs used the Q8_K_XL quant and `--cache-ram-bytes off` (so the speed
test measured raw prompt reading). The cache-off setting also slowed Gufo on the agent jobs, which resend a growing
conversation every round. So I ran two more arms, same scripts and image:

- **G1c**: Gufo + Flash-Next UD-Q4_K_XL as before, with the cache on (3 GiB RAM + 64 GiB disk; memory was tight).
- **G3**: Gufo + Qwen4-35B-A3B UD-Q4_K_XL, cache 14 GiB RAM + 64 GiB disk, 200k context, server effort medium.

| | Halogen | Gufo / Flash-Next, cache off | Gufo / Flash-Next, cache on | Gufo / Qwen4 Q8, cache off | **Gufo / Qwen4 Q4, cache on** | Crucible / Qwen4 |
|:--|:-:|:-:|:-:|:-:|:-:|:-:|
| Decode 1k / 16k / 64k (tok/s) | 81 / 61 / 71 | 48 / 52 / 52 | 64 / 59 / 53 | 52 / 48 / 51 | **94 / 93 / 86** | 81 / 85 / 83 |
| Prefill 64k (tok/s) | 834 | 1620 | 1676 | 1068 | 2908 | **3142** |
| First token, fresh 64k prompt | 61 s | 32 s | 31 s | 48 s | 18 s | **16 s** |
| First token, next turn at 64k | 0.14 s | - | 3.4 s | - | **0.14 s** | - |
| First token, 64k, 3 at once | 65 s | 96 s | 84 s | 138 s | 50 s | **32 s** |
| HumanEval+ | **92.7 %** | 91.5 % | 91.5 % | 91.5 % | 90.2 % | 90.2 % |
| 3 research jobs | 6.1 min | 10.7 min | 6.7 min | 9.6 min | 8.2 min | **4.0 min** |
| Finished on its own, tool calls | 3/3, 52 | 2/3, 65 | 2/3, 69 | 3/3, 48 | 0/3, 83 | 3/3, 41 |

- **Q4 is what makes Gufo + Qwen4 fast here**: decode up about 75 % and prefill 2.7x over Q8. One request at a time it
  now matches Crucible; with three long prompts at once Crucible still starts sooner.
- **The cache matters for agents**: Gufo + Flash-Next went from 10.7 to 6.7 minutes on the research jobs with the cache
  on, about level with Halogen, which has its own cache (0.14 s to start a follow-up turn). It doesn't change the speed
  test, which starts every prompt with a random line.
- **Gufo + Qwen4 Q4 answered all three jobs correctly but never stopped on its own** (83 tool calls, against 48 at Q8).
  One run each, so that may be noise.
- New script: `cache_check.py` (fresh long prompt, follow-up turn, same again). Raw data in `results/engines/G1c/`,
  `G3/` and `halogen/cache.jsonl`; charts `charts/update-*.png` with their numbers in `.csv`.

## What's here

| File | What it does |
|:--|:--|
| `cache_check.py` | Time to first token on a fresh long prompt, then on a follow-up turn: shows whether the server's prompt cache helps an agent. |
| `engine_speed.py` | Prefill, decode and time to first token from the streamed reply. Same method for every engine; 1k/16k/64k prompts, 1 and 3 at once. |
| `humaneval_run.py` | Generates HumanEval+ answers (EvalPlus 0.3.1): temperature 0, thinking off, max_tokens 1024. |
| `humaneval_score.sh` | Scores them in a podman container with **no network**, because it runs the model's code. |
| `effort_proxy.py` | A small proxy in front of your server that caps `reasoning_effort` for chosen clients only (by API key or IP). Streams pass straight through. |
| `agent_replay.py` | Replays agent jobs as real tool-calling sessions at each effort / round-limit arm. Tools: web search (DuckDuckGo lite, paced and cached), page fetch, and optional read-only notes search. |
| `jobs/` | The 4 web research jobs: messages, tool schemas, and the grading list I used. |
| `examples/` | A template for a notes-lookup job of your own. |
| `results/` | Raw results: `engines/<arm>/` and `effort/runs.jsonl`. |
| `charts/` | The PNGs and `make_charts.py`. |

Python 3.11+, standard library only, except EvalPlus for the HumanEval scripts and matplotlib for the charts.

## How I ran each engine

Each engine ran alone, with the others stopped, in a rootless podman container with the GPU passed through:

```sh
podman run -d --name engine-test --network host --device /dev/kfd --device /dev/dri \
  --group-add keep-groups --security-opt seccomp=unconfined -v /path/to/models:/path/to/models:ro \
  <image> <command below>
```

**Gufo 0.40.0** (`ghcr.io/gufo-org/toolboxes/gufo-runtime`, image version 0.40.0, engine 37f2000), Qwen3.8 Flash-Next:

```sh
gufo serve llm -m Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00004.gguf \
  --speculative mtp --mtp-model mtp-Qwen3.8-Flash-Next-shared-Q8_0.gguf --served-model-name engine \
  -i 127.0.0.1 -p 8741 -j 3 -c 73728 --cache-ram-bytes off
```

The Qwen4-35B-A3B run was the same, with `Qwen4-35B-A3B-UD-Q8_K_XL-00001-of-00002.gguf` and `mtp-Qwen4-35B-A3B-Q8_0.gguf`.

The update runs (G1c, G3) added `--userns=keep-id` to `podman run`: Gufo runs as uid 1000 inside the image and refuses a
cache folder it doesn't own ("invalid cache ownership lock"). G3:

```sh
gufo serve llm -m Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
  --speculative mtp --mtp-model mtp-Qwen4-35B-A3B-Q8_0.gguf --served-model-name engine \
  -i 127.0.0.1 -p 8741 -j 3 -c 200192 --reasoning-effort medium \
  --cache-ram-bytes 15032385536 --cache-disk /path/to/cache/G3 --cache-disk-bytes 68719476736
```

G1c was the Flash-Next line above with `--cache-ram-bytes 3221225472 --cache-disk /path/to/cache/G1c --cache-disk-bytes 68719476736`.

**Crucible 0.42.10** ([jaedync/crucible-strix-halo](https://github.com/jaedync/crucible-strix-halo)). I built it with podman from the `v0.42.10` tag using its own Dockerfile (base `rocm/dev-ubuntu-24.04:7.2.4`), then ran Qwen4-35B-A3B EXL3 5.05bpw with defaults:

```sh
<crucible image> /path/to/Qwen4-35B-A3B-EXL3-5.05bpw --host 127.0.0.1 --port 8742 --streams 3 --ctx 73728
```

**Halogen 0.21.0** was my running server, with its stock Qwen3.8 Flash-Next checkpoint and default settings.

## How to run the tests

```sh
# speed (any OpenAI-compatible server; model id from GET /v1/models)
ENGINE_URL=http://127.0.0.1:8742 ENGINE_MODEL=<id> CORPUS=<text file> OUT=results/my-speed python3 engine_speed.py

# HumanEval+
python3 -m venv evalplus-venv && evalplus-venv/bin/pip install evalplus==0.3.1
OPENAI_API_KEY=none OUT=results/my-humaneval evalplus-venv/bin/python humaneval_run.py mine http://127.0.0.1:8742/v1 <id>
sh humaneval_score.sh results/my-humaneval

# agent jobs at one arm, or all six (xhigh/medium x round limits, plus high-r15)
ENGINE_URL=http://127.0.0.1:8742 ENGINE_MODEL=<id> ARMS=medium-r15 python3 agent_replay.py results/my-agent.jsonl
```

`agent_replay.py` asks for thinking with `"enable_thinking": true` and sends `reasoning_effort` per arm; the xhigh arms send no field. If your server ignores those fields, every arm will behave the same. At the round limit, the model gets one last call with no tools and an "answer now" message; that run is marked `forced`. Grading is by hand against each job's `must_contain` list.

## Tests not included here, and how to repeat them with your own data

Some parts of my runs used my own data, so they aren't in this repo. Here's how to do the same with yours:

- **The notes-lookup job** (5th job in the effort test; it asked a question about my own notes):
  - Copy `examples/notes-lookup-template.json` into a jobs folder.
  - Write a question your notes answer, ideally one where a later note corrects an earlier one. That's what separated the round limits in my run: only the 15-round arms found the correction.
  - Fill in `must_contain`, then run:
    `NOTES_DIR=/path/to/your/notes JOBS_DIR=/path/to/your/jobs ENGINE_URL=... ENGINE_MODEL=... python3 agent_replay.py out.jsonl`
  - Without `NOTES_DIR`, the notes tools refuse every call.
- **Short agent chores** (a daily report and a link-log clean-up my agent does; 1–2 tool calls each, the same at every setting):
  - Capture one real request your agent sends: the `messages` and `tools` fields of its `/v1/chat/completions` body. Logging at a proxy in front of your server works.
  - Save it as a job file in the format of `jobs/*.json`.
  - `agent_replay.py` only implements web_search, web_extract, search_files and read_file. Add any other tool your agent needs in `tool()`, read-only.
- **The speed corpus:** any plain-text file of about 250 KB or more works; the script repeats it to fill the 64k prompt. I used a file of open-source license texts and documentation.
- **The search cache** (`ddg-cache.json`) isn't included. It builds on your first run, and your results will differ from mine as the web changes.
- **HumanEval+ per-problem answers** aren't included, only timings and scores. `humaneval_run.py` regenerates them in about 10 minutes per engine.
- **The Halogen baseline was taken live.** For a clean comparison, measure your own server alone. For a realistic one, measure it under its normal load, and say which in your results.
- **Crucible on Flash-Next (EXL3 4.18bpw)** wasn't run: it needs about 120 GB free, and I had 116 GB with my other services. To try it, use Crucible's documented Flash-Next settings from its README.
- **Forcing medium effort for one client:** my real proxy also logs every request and identifies local processes, which is specific to my setup. `effort_proxy.py` is a small standalone version with the same rule: it picks out clients by API key (stored as a hash) or by IP address. See its header.

## Caveats

- One machine, one day, temperature 0, 1–2 runs per speed cell.
- The quantizations differ: GGUF Q4_K_XL and Q8_K_XL, and EXL3 5.05bpw. So do the model sizes.
- HumanEval+ is one narrow code test, and the agent results are a handful of jobs graded by hand.

## License

MIT. See `LICENSE`.
