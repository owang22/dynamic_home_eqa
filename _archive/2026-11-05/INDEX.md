# Archive 2026-11-05: what was moved here and why

Moved by a Claude Code cleanup session on 2026-11-05 (see `../../REPO_MAP.md`). **Nothing was deleted.** Every
file keeps its original relative path under `_archive/2026-11-05/`, so `go2/lab_agent/server.py.bak_X` is now
`_archive/2026-11-05/go2/lab_agent/server.py.bak_X`. To put one back: `mv _archive/2026-11-05/<path> <path>`
(or `git mv` for the one tracked file).

46 files in the first pass, 1,455,700 bytes (1.46 MB), plus five more later the same day (50,577 bytes). One was tracked by git (moved with `git mv`, so `git log
--follow` still traces it); the other 45 were untracked and stay ignored here through the `*.bak_*` rule in
`.gitignore`, so only this index is in git for them.

## Why these were safe to move

- **Superseded copies.** Every file is a hand-made backup (`<file>.bak_<date>_<reason>`) of a file whose current
  version sits next to it, or a backup that code wrote on rewrite (`go2/memory_lab/diagnosis/study.py` renames
  `results.jsonl` to `results.jsonl.bak_<unix time>`; nothing reads those back).
- **Referenced by nothing.** Each basename, plus the generic patterns `.bak_20`, `pre_tv_rename`, `.bak_17929`,
  `_swapped`, `*.bak`, was grepped over the whole repo (code, configs, notes, result JSONs, data; only `.git/` and
  `third_party/` skipped). The only hits were `.gitignore`'s `*.bak_*` rule, mypy cache noise, and two prose logs.
  Files those logs name (`go2/OVERNIGHT_2026-10-23.md` names `*.bak_2026-10-23`; `go2/data/memory_lab/lead_notes.md`
  names `SYSTEM.md.bak_2026-10-25_pre_readingtools`) were **left in place** in `go2/lab_agent/`.
- **No code globs them.** `go2/lab_agent/console_page.py` reads `console_page.html` by exact name; Python can't
  import a `.py.bak_*` file; pytest doesn't collect `test_*.py.bak_*`; `src/dynamic_home_eqa/env/anchor_census.py`
  loads `<scene_id>.json` by exact name.
- **Not used by a running process.** `lsof +D` on `go2/lab_agent`, `go2/data/memory_lab/diagnosis` and
  `data/anchor_census` showed nothing open; the live console (`console_page.py`, `go2/console/log_events.py`) only
  holds `go2/data/lab_agent/{agent_turn.lock, console_page.log}`.
- **Outside the excluded trees** (`go2/memory_lab/summer_arms/`, `go2/data/memory_lab/summer_arms/`,
  `prior_work/src/{self_improve,baselines}`, `prior_work/results/self_improve/paper`,
  `prior_work/results/memoryWorkshop/camera_ready`).

## Every move

| original path | new path | size (bytes) | last modified | git | why |
|---|---|---|---|---|---|
| `data/anchor_census/102343992.json.pre_tv_rename.bak` | `_archive/2026-11-05/data/anchor_census/102343992.json.pre_tv_rename.bak` | 24,812 | 2026-07-12 23:09 | tracked | copy of 102343992.json from before the TV anchor rename (2026-07-12); current file is 102343992.json |
| `go2/data/memory_lab/diagnosis/results.jsonl.bak_1792920446` | `_archive/2026-11-05/go2/data/memory_lab/diagnosis/results.jsonl.bak_1792920446` | 20,549 | 2026-10-25 02:26 | untracked | old results.jsonl that study.py set aside on a rerun; current file is results.jsonl |
| `go2/data/memory_lab/diagnosis/results.jsonl.bak_1792922021` | `_archive/2026-11-05/go2/data/memory_lab/diagnosis/results.jsonl.bak_1792922021` | 721,752 | 2026-10-25 02:42 | untracked | old results.jsonl that study.py set aside on a rerun; current file is results.jsonl |
| `go2/lab_agent/collect.py.bak_2026-10-24_pre_monitor` | `_archive/2026-11-05/go2/lab_agent/collect.py.bak_2026-10-24_pre_monitor` | 2,911 | 2026-10-23 17:57 | untracked | backup of `collect.py` before an edit; current `collect.py` is next to where it was |
| `go2/lab_agent/console_page.html.bak_2026-10-23_pre_collect` | `_archive/2026-11-05/go2/lab_agent/console_page.html.bak_2026-10-23_pre_collect` | 15,750 | 2026-10-23 17:57 | untracked | backup of `console_page.html` before an edit; current `console_page.html` is next to where it was |
| `go2/lab_agent/console_page.html.bak_2026-10-23_pre_mapv2` | `_archive/2026-11-05/go2/lab_agent/console_page.html.bak_2026-10-23_pre_mapv2` | 23,269 | 2026-10-23 19:22 | untracked | backup of `console_page.html` before an edit; current `console_page.html` is next to where it was |
| `go2/lab_agent/console_page.html.bak_2026-10-23_pre_trace` | `_archive/2026-11-05/go2/lab_agent/console_page.html.bak_2026-10-23_pre_trace` | 12,936 | 2026-10-23 16:24 | untracked | backup of `console_page.html` before an edit; current `console_page.html` is next to where it was |
| `go2/lab_agent/console_page.html.bak_2026-10-24_pre_monitor` | `_archive/2026-11-05/go2/lab_agent/console_page.html.bak_2026-10-24_pre_monitor` | 29,815 | 2026-10-23 19:55 | untracked | backup of `console_page.html` before an edit; current `console_page.html` is next to where it was |
| `go2/lab_agent/console_page.py.bak_2026-10-23_pre_collect` | `_archive/2026-11-05/go2/lab_agent/console_page.py.bak_2026-10-23_pre_collect` | 11,496 | 2026-10-23 17:57 | untracked | backup of `console_page.py` before an edit; current `console_page.py` is next to where it was |
| `go2/lab_agent/console_page.py.bak_2026-10-23_pre_mapv2` | `_archive/2026-11-05/go2/lab_agent/console_page.py.bak_2026-10-23_pre_mapv2` | 12,797 | 2026-10-23 19:22 | untracked | backup of `console_page.py` before an edit; current `console_page.py` is next to where it was |
| `go2/lab_agent/console_page.py.bak_2026-10-24_pre_monitor` | `_archive/2026-11-05/go2/lab_agent/console_page.py.bak_2026-10-24_pre_monitor` | 13,412 | 2026-10-23 19:22 | untracked | backup of `console_page.py` before an edit; current `console_page.py` is next to where it was |
| `go2/lab_agent/console_view.py.bak_2026-10-23_pre_mapv2` | `_archive/2026-11-05/go2/lab_agent/console_view.py.bak_2026-10-23_pre_mapv2` | 14,841 | 2026-10-23 19:24 | untracked | backup of `console_view.py` before an edit; current `console_view.py` is next to where it was |
| `go2/lab_agent/embeddings.py.bak_2026-10-23_pre_textserver` | `_archive/2026-11-05/go2/lab_agent/embeddings.py.bak_2026-10-23_pre_textserver` | 7,338 | 2026-10-23 16:21 | untracked | backup of `embeddings.py` before an edit; current `embeddings.py` is next to where it was |
| `go2/lab_agent/hierarchy/integration.py.bak_2026-10-23_lead` | `_archive/2026-11-05/go2/lab_agent/hierarchy/integration.py.bak_2026-10-23_lead` | 6,848 | 2026-10-23 01:21 | untracked | backup of `integration.py` before an edit; current `integration.py` is next to where it was |
| `go2/lab_agent/hierarchy/integration.py.bak_2026-10-23_pre_z690vlm` | `_archive/2026-11-05/go2/lab_agent/hierarchy/integration.py.bak_2026-10-23_pre_z690vlm` | 8,286 | 2026-10-23 11:47 | untracked | backup of `integration.py` before an edit; current `integration.py` is next to where it was |
| `go2/lab_agent/hierarchy/tests/test_integration.py.bak_2026-10-23_pre_z690vlm` | `_archive/2026-11-05/go2/lab_agent/hierarchy/tests/test_integration.py.bak_2026-10-23_pre_z690vlm` | 3,172 | 2026-10-23 11:48 | untracked | backup of `test_integration.py` before an edit; current `test_integration.py` is next to where it was |
| `go2/lab_agent/hierarchy/tools.py.bak_2026-10-23_lead` | `_archive/2026-11-05/go2/lab_agent/hierarchy/tools.py.bak_2026-10-23_lead` | 4,931 | 2026-10-23 01:21 | untracked | backup of `tools.py` before an edit; current `tools.py` is next to where it was |
| `go2/lab_agent/hierarchy/tools.py.bak_2026-10-23_pre_allowreal` | `_archive/2026-11-05/go2/lab_agent/hierarchy/tools.py.bak_2026-10-23_pre_allowreal` | 5,110 | 2026-10-23 18:12 | untracked | backup of `tools.py` before an edit; current `tools.py` is next to where it was |
| `go2/lab_agent/memory.py.bak_2026-10-23_pre_backends` | `_archive/2026-11-05/go2/lab_agent/memory.py.bak_2026-10-23_pre_backends` | 21,732 | 2026-10-23 18:41 | untracked | backup of `memory.py` before an edit; current `memory.py` is next to where it was |
| `go2/lab_agent/memory.py.bak_2026-10-23_pre_locnotice` | `_archive/2026-11-05/go2/lab_agent/memory.py.bak_2026-10-23_pre_locnotice` | 20,801 | 2026-10-23 11:25 | untracked | backup of `memory.py` before an edit; current `memory.py` is next to where it was |
| `go2/lab_agent/memory.py.bak_2026-10-23_pre_textserver` | `_archive/2026-11-05/go2/lab_agent/memory.py.bak_2026-10-23_pre_textserver` | 20,926 | 2026-10-23 16:23 | untracked | backup of `memory.py` before an edit; current `memory.py` is next to where it was |
| `go2/lab_agent/memory.py.bak_2026-10-23_pre_vlmfallback` | `_archive/2026-11-05/go2/lab_agent/memory.py.bak_2026-10-23_pre_vlmfallback` | 21,035 | 2026-10-23 18:33 | untracked | backup of `memory.py` before an edit; current `memory.py` is next to where it was |
| `go2/lab_agent/memory.py.bak_2026-10-24_pre_walkpics` | `_archive/2026-11-05/go2/lab_agent/memory.py.bak_2026-10-24_pre_walkpics` | 23,017 | 2026-10-24 15:10 | untracked | backup of `memory.py` before an edit; current `memory.py` is next to where it was |
| `go2/lab_agent/server_next.py.bak_2026-10-24_swapped` | `_archive/2026-11-05/go2/lab_agent/server_next.py.bak_2026-10-24_swapped` | 43,694 | 2026-10-24 16:46 | untracked | the *_next draft after it was swapped in as the live file (2026-10-24) |
| `go2/lab_agent/server.py.bak_2026-10-23_lead_pre_hierarchy` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23_lead_pre_hierarchy` | 25,434 | 2026-10-23 01:21 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-23_pre_consoleview` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23_pre_consoleview` | 28,219 | 2026-10-23 18:56 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-23_pre_locatefix` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23_pre_locatefix` | 27,415 | 2026-10-23 18:40 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-23_pre_locnotice` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23_pre_locnotice` | 25,805 | 2026-10-23 11:25 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-23_pre_newmap` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23_pre_newmap` | 27,055 | 2026-10-23 16:04 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-23_pre_skills` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23_pre_skills` | 27,182 | 2026-10-23 18:25 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-24_pre_autorelease` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-24_pre_autorelease` | 43,694 | 2026-10-24 17:20 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-24_pre_viewspots` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-24_pre_viewspots` | 29,593 | 2026-10-24 16:58 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-23_lead_pre_hierarchy` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-23_lead_pre_hierarchy` | 3,579 | 2026-10-23 01:21 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_locnotice` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_locnotice` | 3,896 | 2026-10-23 11:25 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_newmap` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_newmap` | 4,230 | 2026-10-23 16:04 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_notes` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_notes` | 4,520 | 2026-10-23 16:25 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_skills` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-23_pre_skills` | 4,728 | 2026-10-23 18:28 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-24_pre_autorelease` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-24_pre_autorelease` | 7,821 | 2026-10-24 17:20 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-24_pre_lessons` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-24_pre_lessons` | 5,825 | 2026-10-24 15:10 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-24_pre_viewspots` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-24_pre_viewspots` | 7,117 | 2026-10-24 16:58 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/SYSTEM_next.md.bak_2026-10-24_swapped` | `_archive/2026-11-05/go2/lab_agent/SYSTEM_next.md.bak_2026-10-24_swapped` | 7,821 | 2026-10-24 16:46 | untracked | the *_next draft after it was swapped in as the live file (2026-10-24) |
| `go2/lab_agent/vlm_backends.json.bak_2026-10-28` | `_archive/2026-11-05/go2/lab_agent/vlm_backends.json.bak_2026-10-28` | 57 | 2026-10-28 18:45 | untracked | backup of `vlm_backends.json` before an edit; current `vlm_backends.json` is next to where it was |
| `go2/lab_agent/web.py.bak_2026-10-23_pre_collect` | `_archive/2026-11-05/go2/lab_agent/web.py.bak_2026-10-23_pre_collect` | 20,493 | 2026-10-23 17:57 | untracked | backup of `web.py` before an edit; current `web.py` is next to where it was |
| `go2/lab_agent/web.py.bak_2026-10-23_pre_trace` | `_archive/2026-11-05/go2/lab_agent/web.py.bak_2026-10-23_pre_trace` | 14,814 | 2026-10-23 16:24 | untracked | backup of `web.py` before an edit; current `web.py` is next to where it was |
| `go2/lab_agent/web.py.bak_2026-10-24_pre_monitor` | `_archive/2026-11-05/go2/lab_agent/web.py.bak_2026-10-24_pre_monitor` | 21,685 | 2026-10-23 17:58 | untracked | backup of `web.py` before an edit; current `web.py` is next to where it was |
| `go2/lab_agent/web.py.bak_2026-10-24_pre_stopresume` | `_archive/2026-11-05/go2/lab_agent/web.py.bak_2026-10-24_pre_stopresume` | 23,487 | 2026-10-24 16:36 | untracked | backup of `web.py` before an edit; current `web.py` is next to where it was |

### Added later the same day (R1, after Oliver's OK)

These five were held back above because prose logs name them. Oliver approved moving them; the prose now
points here (`go2/OVERNIGHT_2026-10-23.md`, and `go2/data/memory_lab/lead_notes.md` once the Go2 run there had
finished). Nothing had them open (`lsof +D go2/lab_agent` was empty), and the live console writes only under
`go2/data/lab_agent/`, not `go2/lab_agent/`.

| original path | new path | size (bytes) | last modified | git | why |
|---|---|---|---|---|---|
| `go2/lab_agent/memory.py.bak_2026-10-23` | `_archive/2026-11-05/go2/lab_agent/memory.py.bak_2026-10-23` | 14,984 | 2026-10-22 15:45 | untracked | backup of `memory.py` before an edit; current `memory.py` is next to where it was |
| `go2/lab_agent/server.py.bak_2026-10-23` | `_archive/2026-11-05/go2/lab_agent/server.py.bak_2026-10-23` | 20,091 | 2026-10-22 15:45 | untracked | backup of `server.py` before an edit; current `server.py` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-23` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-23` | 3,207 | 2026-10-22 15:46 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |
| `go2/lab_agent/README.md.bak_2026-10-23` | `_archive/2026-11-05/go2/lab_agent/README.md.bak_2026-10-23` | 4,320 | 2026-10-22 16:04 | untracked | backup of `README.md` before an edit; current `README.md` is next to where it was |
| `go2/lab_agent/SYSTEM.md.bak_2026-10-25_pre_readingtools` | `_archive/2026-11-05/go2/lab_agent/SYSTEM.md.bak_2026-10-25_pre_readingtools` | 7,975 | 2026-10-25 07:32 | untracked | backup of `SYSTEM.md` before an edit; current `SYSTEM.md` is next to where it was |

### R8, the same day: an empty stray folder

| original path | new path | size | last modified | git | why |
|---|---|---|---|---|---|
| `prior_work/llm_prior_cache/` (holding only an empty `self_improve/`) | `_archive/2026-11-05/prior_work/llm_prior_cache/` | empty | 2026-11-02 17:57 | untracked (ignored by `llm_prior_cache/`) | empty; the real cache is the top-level `llm_prior_cache/`. A `prior_work/src/self_improve` or `stronger_model` script run from `prior_work/` without `--cache ../llm_prior_cache/self_improve` uses the default `llm_prior_cache/self_improve` and recreates this folder (with cache misses) |

## Seen but not moved (listed in `../../REPO_MAP.md`, "Proposed restructure")

- (The five `go2/lab_agent/` backups first listed here were moved later the same day; see the table above.)
- **Still in place:** `go2/data/lab_agent/{index.jsonl.bak_2026-10-23_pre_backfill, index.jsonl.bak_2026-10-28_1847_pre_merge,
  places.json.bak_2026-10-23_oldmap}`: in the directory the live console writes; the first is named in
  `go2/OVERNIGHT_2026-10-23.md`.

## The other archives (don't confuse them with this one)

- `/home/oliver/robot/dynamic_home_eqa_archive/`: 13 GB moved **out of** the repo on 2026-09-29 (see
  `../../ARCHIVE_MANIFEST.md`).
- `prior_work/archive/`, `prior_work/superseded/`: July-September strands, archived before the 2026-10-07 move.
- This folder, `_archive/`: dated in-repo archives from cleanups, one subfolder per date, each with an INDEX.md.
