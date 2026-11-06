# Repository map (2026-11-05)

What every folder is, who writes and reads it, whether it is still in use, and which of the look-alike folders is
the real one. Sizes are `du -sh` on cheetah on 2026-11-05; "last modified" is the newest file inside. "Tracked"
means in git; most data is not. Start with **Look-alikes** if you are lost.

Status words: **active** (something writes it this week), **in use** (read by active code, not written),
**finished** (done, kept for reproduction), **superseded** (replaced by the folder named).

## Top level of `dynamic_home_eqa/`

| path | what | written by / read by | status | size | last modified |
|---|---|---|---|---|---|
| `go2/` | everything for the lab's Go2 dog run from cheetah: lab agent and console, memory studies, localization study, console clients (table below) | many sessions; see below | **active** | 28 G (19 G is `go2/data/`, untracked) | 2026-11-05 |
| `prior_work/` | every strand from before 2026-10-07, moved here under the same relative paths, plus the workshop camera-readies (table below) | `prior_work/src/*` writes `prior_work/results/*`; `go2/memory_lab/summer_arms/` imports `prior_work/src` | mostly finished; camera-readies **active** | 23 G | 2026-11-05 |
| `navigation/` | the control PC's console, agent API, localization notes, route planner, gait | owned and pushed by the Z690 agent | active | 5.3 M | 2026-10-28 |
| `planning/` | high-level decisions for the dog (what to do next, turned into console calls) | cheetah; only a README so far | new, empty | 8 K | 2026-10-25 |
| `simulation/` | H100 simulation experiments (`lab_history/`), building on `go2/lab_routine_sim/` and `3d_rendering/` | owned by the H100 agent; `go2/memory_lab/report/` reads `simulation/lab_history/baselines/` | active elsewhere (H100) | 24 M | 2026-10-25 |
| `3d_rendering/` | lived-home generator in HSSD homes, renders, VLM question trials, render-methods trial | its own `src/`, writes its `results/` | finished since 2026-10-19 | 721 M | 2026-10-19 |
| `robot_brain/` | HTTP "where is X" planning/judging service for the old ROS route | `go2/run.sh search` (ROS route, unused since 10-14) | dormant | 232 M | 2026-10-19 |
| `src/dynamic_home_eqa/` | the shared package on the import path: model client, response cache, spend cap, HSSD utilities | imported by `3d_rendering/`, `go2/` studies | in use | 1.5 M | 2026-10-13 |
| `tests/` | one test of the shared package (`test_hosted_adapter.py`) | pytest | in use | 80 K | 2026-10-13 |
| `data/` | symbolic-simulator datasets (`situation_sim/`, incl. the self_improve household banks), HSSD anchor census | read by `src/` (`paths.py`) and by `prior_work/` scripts via `../data/...` | in use (read only) | 1.8 G | 2026-10-02 |
| `llm_prior_cache/` | model-response cache, ~180,000 JSON files; subfolders per strand (`self_improve/`, `stronger_model/`, ...) | `src/dynamic_home_eqa` cache; `prior_work` code as `../llm_prior_cache/<strand>` | **active**; untracked | 983 M | 2026-11-05 |
| `third_party/` | HSSD, habitat and other clones | read by `3d_rendering/`, `src/` | in use; untracked | 5.9 G | 2026-07-18 |
| `coordination/`, `COORDINATION.md` | the live git mailbox between the cheetah, Z690 and H100 agents | all three agents | **active** | 340 K | 2026-10-30 |
| `_archive/` | dated in-repo archives from cleanups, one folder per date, each with an `INDEX.md` | this cleanup | new 2026-11-05 | 1.5 M | 2026-11-05 |
| `README.md`, `ARCHIVE_MANIFEST.md`, `REPO_MAP.md` | overview; record of the 09-29 move out and the 10-07 move into `prior_work/`; this map | - | reference | - | - |
| `.env`, `env.sh`, `pyproject.toml` | machine paths and endpoints; `pip install -e .` | everything | in use | - | 2026-10-19 |

There is **no top-level `results/` any more**. It moved to `prior_work/results/` on 2026-10-07, but 186 files
(scripts, notes, result JSONs) still name `/home/oliver/robot/dynamic_home_eqa/results/...`. Read such paths as
`prior_work/results/...`.

## Inside `go2/`

| path | what | written by / read by | status | size | last modified |
|---|---|---|---|---|---|
| `go2/lab_agent/` | the live lab-dog agent (Opus, MCP tools), phone/console page, picture memory code | `console_page.py` **runs now** (pid 180228); memory code also imported by `go2/memory_lab/` | **active** | 15 M | 2026-10-28 |
| `go2/console/` | clients of the control PC's console API (rounds, viewpoints, anchors); `log_events.py` **runs now** (pid 1628) | writes `go2/data/event_logs/` | **active** (logger) | 148 K | 2026-10-19 |
| `go2/memory_lab/` | memory-study **code** (arch, experiments, vlm_compare, diagnosis, report, grounded, summer_arms); see its README | writes `go2/data/memory_lab/` | **active** (`summer_arms/`, `summer_arms/v3/`); the rest finished | 8.0 M | 2026-11-05 |
| `go2/evidence_memory/` | which memory keeps the right scenes (simulation + `lab.py`); `RESULTS.md` | its own scripts | finished | 65 M | 2026-10-23 |
| `go2/lab_routine_sim/` | can a model learn the lab's hidden routines (2026-10-17); `RESULTS.md` | its own scripts; `simulation/` builds on it | finished | 19 M | 2026-10-19 |
| `go2/localization/` | offline localization study (drift, PGO, visual relocalization); `REPORT.md` | its own scripts; 8.7 G of `visual/` is untracked | finished 2026-10-23 | 9.0 G | 2026-10-23 |
| `go2/collection_analysis/` | merges picture descriptions into the lab-agent index | writes `go2/data/lab_agent/index.jsonl` | finished | 100 K | 2026-10-28 |
| `go2/go2_patrol/`, `go2/docker/`, `go2/patches/`, `go2/run.sh`, `go2/check_connection.py`, `go2/tests/` | the earlier ROS-driver-in-Docker route | `run.sh` | dormant since 2026-10-14 | < 200 K | 2026-10-16 |
| `go2/data/` | robot data, **not in git** (`.gitignore`): `lab_agent/` (picture memory, console logs; live), `memory_lab/` (study outputs; `summer_arms/` live), `localization_runs/` (17 G), `event_logs/` (414 M), `collection/`, `memory_pressure/`, `trail_cache/`, `patrols/`, `handover/`, `models/` | the code folders above | **active** | 19 G | 2026-11-05 |

## Inside `prior_work/`

| path | what | written by / read by | status | size | last modified |
|---|---|---|---|---|---|
| `prior_work/src/` | code of the old strands (self_improve, baselines, situation_sim, revamp_v2, dynbelief, ...) | run as `cd prior_work && PYTHONPATH=src`; `go2/memory_lab/summer_arms/` imports `self_improve` and `baselines` | `self_improve/`, `baselines/` in use (owned by another session); rest finished | 9.6 M | 2026-11-03 |
| `prior_work/results/` | outputs of the old strands, incl. the CSIR camera-ready runs (`self_improve/camera_ready/`); see `prior_work/results/README.md`. `self_improve/paper` and `memoryWorkshop` are symlinks into `papers/` | `prior_work/src/*`, paper scripts | finished | 20 G | 2026-11-05 |
| `prior_work/papers/` | **one folder per workshop paper** (since 2026-11-05): `csir/` (paper, link to the runs, submitted copy), `memory_workshop/` (draft, camera_ready, submitted copy), `uncertainty/`; see `prior_work/papers/README.md` | paper scripts, run from `prior_work/` | finished (papers submitted) | 3.2 G | 2026-11-05 |
| `prior_work/corl2026_workshops/` | only its README and three symlinks into `papers/` | - | superseded by `papers/` | 8 K | 2026-11-05 |
| `prior_work/coordination/` | September screening-study board and usage meter | nobody | finished | 5.0 M | 2026-10-07 |
| `prior_work/archive/`, `prior_work/superseded/` | July-September material archived before the move | nobody | finished | 52 M | 2026-09-09 |
| `prior_work/banks/`, `profiles/`, `configs/`, `atus/`, `casas/` | inputs of the old strands (household banks, profiles, time-use data) | `prior_work/src/*` | finished | 142 M | 2026-09-22 |
| `prior_work/reports/`, `docs/`, `visualization/`, `tests/` | write-ups, docs, viewers and tests of the old strands | - | finished | 4.2 M | 2026-10-07 |
| ~~`prior_work/llm_prior_cache/`~~ | was an empty stray; archived 2026-11-05 (R8). Scripts run from `prior_work/` without `--cache ../llm_prior_cache/self_improve` recreate it | - | archived | - | - |

## Look-alikes, and which one is canonical

1. **Three `dynamic_home_eqa` trees, plus five archives.**
   - `dynamic_home_eqa/`: **canonical**, the repository (branch `main`).
   - `/home/oliver/robot/_archive/dynamic_home_eqa_fm/` (moved there 2026-11-05 by R3; the old path
     `/home/oliver/robot/dynamic_home_eqa_fm` is now a symlink to it): a **git worktree of this same repo** on
     branch `fm-memory`, stale since 2026-09-21. Still a data source: `prior_work/src/self_improve/frozen_household.py`,
     `prior_work/src/baselines/patrol/leak_audit.py` and `prior_work/results/memory_cl/*.py` read its
     `results/fm_memory/` (1.0 G, untracked) by absolute path, now the `_archive/` one.
   - `dynamic_home_eqa_archive/`: 13 G **moved out** of the repo on 2026-09-29 (`ARCHIVE_MANIFEST.md`). Not git.
   - In the repo: `_archive/<date>/` (cleanups), `prior_work/archive/` and `prior_work/superseded/` (summer).
2. **`results/` folders.**
   - `prior_work/results/`: **canonical** for every pre-October strand and the camera-readies.
   - `results/` at the top: gone since 10-07; old absolute paths still name it.
   - `dynamic_home_eqa_archive/results/`: older finished runs moved out 09-29.
   - `3d_rendering/results/`, `go2/localization/results/`, `go2/localization/visual/results/`,
     `go2/lab_agent/hierarchy/{replay,watch_data}/results/`,
     `navigation/route_planning/2026-10-25_go_to_failures/results/`: each is that study's own output. Not related.
3. **`memory_lab`: code vs data.**
   - `go2/memory_lab/`: **canonical code**.
   - `go2/data/memory_lab/`: its **data** (untracked). Same subfolder names on both sides since 2026-11-05 (R6:
     data `exp/` → `experiments/`, `vlm/` → `vlm_compare/`; `exp` and `vlm` remain as symlinks). `summer_arms/`
     is on both sides.
4. **`self_improve`, seven places.**
   - `prior_work/src/self_improve/`: **canonical code**.
   - `prior_work/results/self_improve/`: its runs.
   - `prior_work/papers/csir/paper/`: **canonical CSIR paper source** (old path `results/self_improve/paper` is a symlink).
   - `data/situation_sim/self_improve/`: the household banks it reads (946 M).
   - `llm_prior_cache/self_improve/`: **canonical cache**. An empty `prior_work/llm_prior_cache/self_improve/` was
     archived (R8); if it reappears, a run missed the real cache.
   - `go2/memory_lab/summer_arms/`: the same memory arms re-run on the Go2.
   - `/home/oliver/robot/self-improving-robot-mem/`: the public **release** (finished).
5. **`camera_ready` and `memoryWorkshop`.** Since 2026-11-05 everything for a paper is under `prior_work/papers/`
   (old paths are symlinks).
   - Memory workshop:
     - `prior_work/papers/memory_workshop/camera_ready/`: **canonical** camera-ready (was `results/memoryWorkshop/camera_ready/`).
     - `prior_work/papers/memory_workshop/`: the September draft at its top (was `results/memoryWorkshop/`).
     - `prior_work/papers/memory_workshop/submitted_copy/`: the 10-02 copy (was `corl2026_workshops/memory_for_robot_foundation_models/`).
     - `prior_work/papers/csir/submitted_copy/draft_pdf_from_results_memoryWorkshop/`: a copy of the same draft,
       filed under CSIR.
     - `/home/oliver/robot/memory-for-home-robots/`: the release.
   - CSIR:
     - `prior_work/papers/csir/paper/`: **canonical paper** (was `results/self_improve/paper/`). Its figures are in
       `figures/camera_ready/`.
     - `prior_work/results/self_improve/camera_ready/`: the CSIR camera-ready **runs**, not moved (the port-8300
       Qwen server runs inside it); `prior_work/papers/csir/camera_ready_runs` links to it.
     - `prior_work/papers/csir/submitted_copy/`: the 10-02 copy (was `corl2026_workshops/csir_continually_self_improving_robots/`).
   - Uncertainty: `prior_work/papers/uncertainty/` (was `corl2026_workshops/uncertainty_workshop/`).
6. **`coordination`.** `coordination/` is the **live** mailbox. `prior_work/coordination/` is the September board.
   The status line in `~/.claude/settings.json` runs `prior_work/coordination/usage_statusline.py` (fixed 2026-11-05),
   so don't move that folder.
7. **`src` and `tests`.**
   - `src/dynamic_home_eqa/`: **canonical** shared package.
   - `prior_work/src/`: old strands.
   - `3d_rendering/src/`: the generator.
   - `3d_rendering/results/lived_home/hssd_a2/code_frozen/dynamic_home_eqa/`: a frozen copy of the package for one
     run. Don't edit it.
   - Tests: `tests/`, `prior_work/tests/`, `go2/tests/` and `3d_rendering/tests/` each test their own tree.
8. **`localization`.** `go2/localization/` is cheetah's finished offline study. `navigation/localization/` is Z690's
   notes on the live localizer. Neither replaces the other.
9. **Lab-agent memory subfolders.**
   - `go2/lab_agent/{memory_notes, memory_pressure, memory_viz}/` are code and notes.
   - `go2/data/memory_pressure/` and `go2/data/lab_agent/memory_viz/` hold their data.
   - `go2/lab_agent/memory_notes/` has nothing to do with `prior_work/src/self_improve/memory_notes.py`.

## Sibling folders in `/home/oliver/robot/`

**`memory-for-home-robots/`: release, don't modify.** The public code, prompts and data release for the memory
workshop paper "How should a home robot update its memories when human routines change?". It is one commit
(27b0b57, 2026-11-05 00:13), pushed to `github.com/nesl/memory-for-home-robots`. It was built from
`prior_work/papers/memory_workshop/` (the September draft) and the camera-ready analyses. It is self-contained:
`reproduce.sh`, `NUMBERS.md`, `analysis/`, `results/`, `src/`. If the camera-ready changes a number after 11-05,
the release has to be updated separately, from its own clone.

**`uncertainty-for-home-robot-exploration/`: release, don't modify.** The public release for the uncertainty
workshop paper ("being right and knowing when you are wrong come apart"). It holds the eleven figures F1-F11 with
captions, claims and numbers, the narrative and methods notes, the claim audit, and the code and data behind
them. There is no paper draft. One commit (71678ca, 2026-11-05 01:16), pushed to
`github.com/nesl/uncertainty-for-home-robot-exploration`. Its in-repo counterpart is
`prior_work/papers/uncertainty/` (paper material and the confidence-shift code).

**`self-improving-robot-mem/`: release, finished, don't touch.** The public release for the CSIR paper on
continually self-improving robot memory (last-seen, last-seen nightly, claim store, + today's sightings, + history,
ACE-style). It is pushed to `github.com/nesl/self-improving-robot-mem`; the last push was 25ecdde on 2026-11-04,
which Oliver made himself. `reproduce.sh` runs 50 checks, CPU only. Its source is
`prior_work/papers/csir/paper/` and `prior_work/src/self_improve/`. Oliver declared the paper finished on
2026-11-05.

Other siblings, not releases:
- `_archive/dynamic_home_eqa_fm/` (old path `dynamic_home_eqa_fm` is a symlink) and `dynamic_home_eqa_archive/`
  are covered under look-alike 1. `_archive/` at this level is for archived worktrees and loose files.
- `explore-eqa/` (2.5 G) is a clone of Stanford-ILIAD/explore-eqa (upstream 2024) with local edits.
- `moving-object-eqa/` (50 M) is Oliver's June project on EXPRESS-Bench (`owang22/moving-object-eqa`).
- `partnr-planner/` (393 M) is a clean clone of facebookresearch/partnr-planner.
- `kitchen_guess/` (93 M, not git) is the September HD-EPIC "Kitchen Recall" page.
- `datasets` is a symlink to `/mnt/nvme/oliver/robot/datasets/`.
- Five loose `*.py` files from April-May (Cosmos video evals) also sit at this level.

## What the first cleanup pass did (2026-11-05, before the restructure)

- Moved 46 dead backup files (1.46 MB) into `_archive/2026-11-05/`, keeping their relative paths:
  - 43 `*.bak_*` files from `go2/lab_agent/` (5 of them from `hierarchy/`);
  - 2 `results.jsonl.bak_*` files from `go2/data/memory_lab/diagnosis/`;
  - 1 tracked `data/anchor_census/*.pre_tv_rename.bak`.

  Each was grepped over the whole repo with no hits outside prose and `.gitignore`. None was open in a process, and
  none is in an excluded tree. The list, with reasons, is in `_archive/2026-11-05/INDEX.md`.
- Added READMEs that point at the look-alikes: `go2/memory_lab/README.md`, `prior_work/README.md`,
  `prior_work/results/README.md`, `prior_work/coordination/README.md`.
- Nothing was deleted, renamed or rewritten, and no active tree was touched. (The restructure below came later
  the same day.)

## Restructure R1-R8 (Oliver approved all of it on 2026-11-05)

Each item says whether it is done, what moved where, and what was rewritten. The original proposal text is kept
where an item is not done yet.

**R1. Finish the backup sweep.** **DONE in part, 2026-11-05.**
- Moved: `go2/lab_agent/{memory.py,server.py,SYSTEM.md,README.md}.bak_2026-10-23` and
  `go2/lab_agent/SYSTEM.md.bak_2026-10-25_pre_readingtools` → `_archive/2026-11-05/go2/lab_agent/` (listed in
  its INDEX.md). The console writes only under `go2/data/lab_agent/`, and nothing had these open. Pointer added in
  `go2/OVERNIGHT_2026-10-23.md`.
- **Left in place:** `go2/data/lab_agent/{index.jsonl.bak_2026-10-23_pre_backfill,
  index.jsonl.bak_2026-10-28_1847_pre_merge, places.json.bak_2026-10-23_oldmap}`. The live console (pids 180228,
  1628) writes in that folder. Move them when the console is stopped.

**R2. Fix the broken status line.** **DONE by Oliver's coordinator, 2026-11-05.** `~/.claude/settings.json` now points at
`prior_work/coordination/usage_statusline.py`. Don't move `prior_work/coordination/`.

**R3. Retire the `fm-memory` worktree.** **DONE 2026-11-05.**
- Committed its 15 uncommitted code files on `fm-memory` (e52f55222). Left uncommitted: `results/fm_memory/`
  (1.0 G), `data/situation_sim/fm_memory_f1/` (28 M), one log.
- `git worktree move` to **`/home/oliver/robot/_archive/dynamic_home_eqa_fm`**; symlink left at
  `/home/oliver/robot/dynamic_home_eqa_fm`, so the 10 result JSONs and notes naming the old path still resolve.
- Rewrote `/home/oliver/robot/dynamic_home_eqa_fm/` → `/home/oliver/robot/_archive/dynamic_home_eqa_fm/` in:
  `prior_work/src/self_improve/frozen_household.py` (lines 4, 63), `prior_work/src/baselines/patrol/leak_audit.py`
  (lines 20-24), `prior_work/results/memory_cl/decaying_fidelity.py` (line 32),
  `prior_work/results/memory_cl/retention_vs_generalisation.py` (lines 36, 39).
- Result JSONs and prose that name the old path were not rewritten.

**R4. Make the old `results/` paths resolve in code.** **DONE 2026-11-05, option (b): code only, no symlink.**
- The pre-move absolute paths did not all go to `prior_work/results/`. `confidence_shift_2026-09-20/` and
  `regime_search/` went to `dynamic_home_eqa_archive/results/` on 09-29, and `self_improve/` went to
  `prior_work/results/` on 10-07. Each path was rewritten to wherever it exists now:
  - `/home/oliver/robot/dynamic_home_eqa/results/{confidence_shift_2026-09-20,regime_search}` →
    `/home/oliver/robot/dynamic_home_eqa_archive/results/...`
  - `/home/oliver/robot/dynamic_home_eqa/results/self_improve` →
    `/home/oliver/robot/dynamic_home_eqa/prior_work/results/self_improve`
- Files: `prior_work/papers/uncertainty/confidence_shift/driver/watch_fb.sh` (then still under
  `corl2026_workshops/uncertainty_workshop/`), `prior_work/results/memory_cl/{decaying_fidelity,retention_vs_generalisation}.py`,
  `prior_work/results/theory/part2_change_evidence.py`, `prior_work/src/self_improve/{frozen_household,three_prompts}.py`.
  Every rewritten path or template was checked to exist.
- Result JSONs (~180 files) still name the old top-level `results/`; they record what was run and were not touched.
- Not fixed, already broken before: the relative `../../../results/confidence_shift_2026-09-20/...` default in
  `prior_work/src/baselines/patrol/leak_audit.py` (that strand is in `dynamic_home_eqa_archive/`).

**R5. Group each paper's material in one place.** **DONE 2026-11-05**, with one exception.
- Moves (`git mv`; untracked contents moved with their folders), each leaving a **symlink at the old path**:
  - `prior_work/results/self_improve/paper` → `prior_work/papers/csir/paper`
  - `prior_work/results/memoryWorkshop` → `prior_work/papers/memory_workshop` (the three draft files stay at its
    top rather than in a `draft/` subfolder, so the old paths keep resolving through one symlink)
  - `prior_work/corl2026_workshops/csir_continually_self_improving_robots` → `prior_work/papers/csir/submitted_copy`
  - `prior_work/corl2026_workshops/memory_for_robot_foundation_models` → `prior_work/papers/memory_workshop/submitted_copy`
  - `prior_work/corl2026_workshops/uncertainty_workshop` → `prior_work/papers/uncertainty`
- **Not moved:** `prior_work/results/self_improve/camera_ready/`. The Qwen3.8-27B vLLM server on port 8300
  (pid 3134518, up since 11-02) has it as its working directory and writes `qwen_server.log` there.
  `prior_work/papers/csir/camera_ready_runs` is a symlink to it. Move it when that server is restarted: `mv`, then
  replace the link with the folder and leave a symlink at the old path.
- Rewrote `results/self_improve/paper` → `papers/csir/paper`, `results/memoryWorkshop` → `papers/memory_workshop`
  and `corl2026_workshops/<name>` → `papers/<new name>` in 61 `.py` and 3 `.sh` files, plus 5 instruction files
  (`BRIEF.md`, the CSIR `STATUS.md`, three READMEs). `R / "paper/..."` and `SI / "paper/..."` became
  `PAPER / "..."` in four scripts. Not rewritten, on purpose: result/data JSONs and `.txt` reports, the
  `*.running.sh` launch records, prose notes, the release repos, other sessions' memory notes. All of those resolve
  through the symlinks.
- New `.gitignore` block for `prior_work/papers/` that mirrors the rules that applied at the old paths. The set of
  untracked and ignored paths is unchanged.
- 24 of the rewritten files are untracked (the camera-ready sessions never committed them, e.g. all of
  `papers/memory_workshop/camera_ready/`). They are edited in place but not committed.

**R6. Make the `memory_lab` data names match the code.** **DONE 2026-11-05 23:45**, after the Go2 runner exited
("STEP1 ALL DONE 23:44:42"; pids 313353 and 575219 gone; nothing open under `exp/` or `vlm/`).
- `go2/data/memory_lab/exp` → `go2/data/memory_lab/experiments`, `go2/data/memory_lab/vlm` →
  `go2/data/memory_lab/vlm_compare`, with symlinks `exp -> experiments` and `vlm -> vlm_compare`, so absolute paths
  in data files and notes still resolve. Not in git (`go2/data/` is ignored).
- Code rewritten: `experiments/common.py` (`EXP`), `experiments/junk.py` (`OUT`), `experiments/pipeline_0615.sh`,
  `experiments/run_e2_when_frozen.sh`, `experiments/README.md`, `report/build_page.py` (docstring and the four
  loads), `vlm_compare/common.py` (`OUT`), plus `vlm/...` mentions in `vlm_compare/*.py` docstrings and README.
  Those folders were never committed by the session that wrote them, so the edits are in place but **not in git**.
  Only `go2/memory_lab/README.md` is.
- Checked: everything compiles, the `.sh` files pass `bash -n`, and `vlm_compare/report.py` prints its tables.
  `report/build_page.py --out <scratch>` rebuilds the 2.24 MB page with the experiments and VLM sections loaded
  (not "not available").
- `summer_arms/` was not touched.

**R7. Point the top-level docs at this map.** **DONE 2026-11-05.** `README.md` now points at `REPO_MAP.md` and has
rows for `go2/memory_lab/`, `go2/localization/`, `prior_work/papers/`, `_archive/` and `REPO_MAP.md`.
`go2/README.md`'s folder table gained `memory_lab/`, `localization/` and `collection_analysis/`.

**R8. Strays and loose files.** **DONE 2026-11-05.**
- `prior_work/llm_prior_cache/` (empty) → `_archive/2026-11-05/prior_work/llm_prior_cache/` (in its INDEX.md).
  Cause found: about ten scripts in `prior_work/src/{self_improve,stronger_model}/` default to the cwd-relative
  `llm_prior_cache/self_improve`, so a run from `prior_work/` without `--cache ../llm_prior_cache/self_improve`
  recreates the folder and misses the real cache. Not changed. A symlink `prior_work/llm_prior_cache ->
  ../llm_prior_cache` would make those defaults hit the shared cache, but it changes run behavior, so it needs an
  OK of its own.
- The five loose Cosmos scripts → `/home/oliver/robot/_archive/cosmos_evals_2026-05/` (unchanged; README there).
  Nothing referenced them except old Claude transcripts. `/home/oliver/robot/_archive/README.md` lists what that
  folder holds.

**Not proposed:**
- Renaming `go2/memory_lab/summer_arms/` or anything under `prior_work/src/`: live imports.
- Moving `data/`: `src/` and `prior_work/` read it in place.
- Moving `llm_prior_cache/`: cache keys are paths.
- Moving `3d_rendering/critic/scratch/` and `go2/localization/scratch/`: their notes cite their scripts.
