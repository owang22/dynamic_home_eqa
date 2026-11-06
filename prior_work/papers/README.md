# prior_work/papers/: everything for each workshop paper, one folder per paper

Gathered on 2026-11-05 (R5 in `../../REPO_MAP.md`). Run scripts from `prior_work/` as before
(`cd prior_work && PYTHONPATH=src python3 papers/...`). Every old path still works: a symlink is left at each place
a folder came from.

| folder | what | came from (now a symlink) |
|---|---|---|
| `csir/paper/` | **canonical** CSIR paper source (continually self-improving robots): scripts, numbers, figures, `camera_ready_edits.md`. Finished 2026-11-05 | `prior_work/results/self_improve/paper` |
| `csir/camera_ready_runs` | **a symlink** to `../../results/self_improve/camera_ready/` (CSIR camera-ready runs, `STATUS.md`). It was not moved: the Qwen server on port 8300 runs with that folder as its working directory and logs to `qwen_server.log` there | - |
| `csir/submitted_copy/` | 2026-10-02 copy of the CSIR submission | `prior_work/corl2026_workshops/csir_continually_self_improving_robots` |
| `memory_workshop/` | memory-workshop paper: the September draft (`DRAFT_CorlMemoryWorkshop_1.pdf`, checks, overnight report) at the top | `prior_work/results/memoryWorkshop` |
| `memory_workshop/camera_ready/` | **canonical** memory-workshop camera-ready: `BRIEF.md`, `STATUS.md`, sections 1-3, poster, runs | (inside the folder above) |
| `memory_workshop/submitted_copy/` | 2026-10-02 copy of the memory-workshop submission | `prior_work/corl2026_workshops/memory_for_robot_foundation_models` |
| `uncertainty/` | uncertainty-workshop material: confidence-shift notes, figures F1-F11, poster PDFs | `prior_work/corl2026_workshops/uncertainty_workshop` |

The code these use stays in `../src/` (`self_improve/`, `baselines/`), and the run cells they read stay in
`../results/self_improve/`. The public releases are separate repositories in `/home/oliver/robot/`:
`self-improving-robot-mem/`, `memory-for-home-robots/` and `uncertainty-for-home-robot-exploration/`. Don't edit
them from here.

Paths inside result JSONs (and the `*.running.sh` launch records) still say `results/self_improve/paper`,
`results/memoryWorkshop` or `corl2026_workshops/...`. They resolve through the symlinks and were left as written.
