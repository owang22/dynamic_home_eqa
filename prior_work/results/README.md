# prior_work/results/: outputs of the pre-October strands and the two workshop camera-readies

Paths inside these folders (cell.json "bank" fields, result JSONs, scripts) often still say
`/home/oliver/robot/dynamic_home_eqa/results/...`, the location **before** the 2026-10-07 move. That top-level
`results/` no longer exists; read such a path as `prior_work/results/...`. Nothing here was rewritten.

## The confusing ones

| folder | what | status (2026-11-05) |
|---|---|---|
| `self_improve/` | the September self-improving-memory runs (waves, cells, checks, write-ups); 18 GB, mostly untracked run cells | finished |
| `self_improve/paper/` | **canonical** source of the CSIR paper (continually self-improving robots): scripts, numbers, figures, `camera_ready_edits.md` | finished 2026-11-05; owned by another session |
| `self_improve/paper/figures/camera_ready/` | the camera-ready figures of that paper | finished |
| `self_improve/camera_ready/` | the CSIR camera-ready **run outputs**: Qwen ten-home runs, Sonnet pilots, replays, logs; `STATUS.md` | finished 2026-11-05 |
| `memoryWorkshop/` | the memory-workshop draft (Sept): `DRAFT_CorlMemoryWorkshop_1.pdf`, checks, overnight report | finished |
| `memoryWorkshop/camera_ready/` | the memory-workshop camera-ready: `BRIEF.md`, `STATUS.md`, sections 1-3, poster, runs | **active**, due 2026-11-06; owned by another session |

Same names elsewhere, not the same thing:
- `../corl2026_workshops/{csir_continually_self_improving_robots, memory_for_robot_foundation_models}/` are
  2026-10-02 **copies** of the submitted versions.
- `../../../memory-for-home-robots/` and `../../../self-improving-robot-mem/` (in `/home/oliver/robot/`) are the
  public **releases** built from `memoryWorkshop/` and `self_improve/paper/`. Pushed; don't edit them from here.
- `../src/self_improve/` is the code; `../../go2/memory_lab/summer_arms/` runs the same memory arms on the Go2.
- `/home/oliver/robot/dynamic_home_eqa_archive/results/` holds older runs moved out of the repo on 2026-09-29
  (including `self_improve/archive`).

## The rest (all finished)

`situation_sim/`, `stronger_model/`, `rendered_look/`, `memory_cl/`, `theory/`, `closed_loop/`,
`oracle_program_posterior/`: one folder per earlier strand, each written by the matching `../src/<strand>/`.
