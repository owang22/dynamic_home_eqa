# prior_work/: every strand from before 2026-10-07, plus the workshop camera-readies

On 2026-10-07 the old top level was moved here **under the same relative paths** (see `../ARCHIVE_MANIFEST.md`),
so the code still expects to run from here: `cd prior_work && PYTHONPATH=src python3 -m ...`. It is not on the
repo's import path. Most of it is finished. Two parts are still in use in November 2026:

- **Workshop papers:** all in `papers/` since 2026-11-05 (see `papers/README.md`). `papers/csir/paper/` (CSIR,
  finished 2026-11-05), `papers/memory_workshop/camera_ready/` (memory workshop), `papers/uncertainty/`. The old
  paths `results/self_improve/paper`, `results/memoryWorkshop` and `corl2026_workshops/*` are symlinks to them.
  The CSIR runs stay in `results/self_improve/camera_ready/` (`papers/csir/camera_ready_runs` links to it).
- **`src/self_improve/` and `src/baselines/`** are imported read-only by `go2/memory_lab/summer_arms/`
  (`sys.path.insert(0, REPO / "prior_work" / "src")`), so they stay put.

| folder | what | look-alike, and which is canonical |
|---|---|---|
| `src/` | code of the earlier strands (self_improve, baselines, situation_sim, revamp_v2, ...) | `../src/` is the *current* shared package (`dynamic_home_eqa`); this one is the old strands |
| `results/` | their outputs; see `results/README.md` | `../../dynamic_home_eqa_archive/results/` is older, finished runs moved out on 09-29; `../3d_rendering/results/` and `../go2/*/results/` are other studies |
| `papers/` | one folder per workshop paper: source, camera-ready, the 2026-10-02 submitted copy | the public releases are `../../memory-for-home-robots/`, `../../self-improving-robot-mem/`, `../../uncertainty-for-home-robot-exploration/` |
| `corl2026_workshops/` | only its README and three symlinks into `papers/` (moved 2026-11-05) | `papers/` |
| `coordination/` | the September screening-study board and usage meter | the **live** agent mailbox is `../coordination/` |
| `tests/` | tests of the old strands | `../tests/` (one test of the shared package) and `../go2/tests/` |
| `archive/`, `superseded/` | July-September material archived before the move | other archives: `../_archive/` (dated cleanups), `../../dynamic_home_eqa_archive/` |
| (no `llm_prior_cache/` here) | an empty stray of that name was archived 2026-11-05 | the real cache is `../llm_prior_cache/`; from `prior_work/`, pass `--cache ../llm_prior_cache/self_improve` (several scripts default to the cwd-relative `llm_prior_cache/self_improve` and would recreate the stray) |
| `banks/`, `profiles/`, `configs/`, `atus/`, `casas/`, `docs/`, `reports/`, `visualization/` | inputs, configs and reports of the old strands | none |

A full map of the repository, with sizes and the look-alike pairs, is in `../REPO_MAP.md`.
