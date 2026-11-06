# go2/memory_lab/: memory-study code (the data is elsewhere)

**This folder is code.** Its outputs go to the look-alike **`go2/data/memory_lab/`** (not in git; robot data
stays on cheetah). Most scripts write there by absolute path, so don't rename either side without the plan in
`../../REPO_MAP.md`.

| code here | what it is | its data in `go2/data/memory_lab/` | status (2026-11-05) |
|---|---|---|---|
| `data.py`, `memtool.py`, `arch/` | memory systems over the lab dog's real pictures (flat, hier, hybrid, rag, claims) | `arch/` | finished 2026-10-25 overnight |
| `experiments/` | context and pretend-time experiments e1-e3 | `experiments/` (renamed from `exp/` on 2026-11-05; `exp` is a symlink) | finished 2026-10-25 |
| `vlm_compare/` | which vision model describes the pictures best | `vlm_compare/` (renamed from `vlm/` on 2026-11-05; `vlm` is a symlink) | finished 2026-10-25 |
| `diagnosis/` | failure diagnosis from sensor history | `diagnosis/` | finished 2026-10-25 |
| `report/` | builds the overnight page from the four folders above plus `findings.json` | reads `arch/ experiments/ vlm_compare/ diagnosis/`, `findings.json` (plus `simulation/lab_history/baselines/`); `lead_notes.md` there is the overnight timeline | finished |
| `grounded/` (in git) | planted objects, routine bench, visibility and spatial accuracy (10-28 to 11-03) | `grounded/` | finished 2026-11-03 |
| `summer_arms/` | the September self_improve memory arms run on the Go2 routine bench; imports `prior_work/src` read-only | `summer_arms/` | the v2 step-1 run finished 2026-11-05 23:44 (v2 questions retired); `summer_arms/v3/` is new work. Owned by another session; don't move |

Other look-alikes:
- `go2/lab_agent/` is the live lab-dog agent and console (its picture memory is `go2/data/lab_agent/`). `data.py`
  imports `go2/lab_agent/memory.py` and only reads that memory.
- `prior_work/src/self_improve/` is the original self_improve code that `summer_arms/` wraps.
