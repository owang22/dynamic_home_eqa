# Literature review: routine-world memory QA on real Go2 patrol footage

Compiled 2026-11-01. I found every paper listed here with a working link (alphaXiv/arXiv/project page). Numbers come from the paper text or abstract I actually read. Anything I am recalling from memory and did not re-verify is marked **(unverified)**. Venue is given only when the page stated it, or marked "believed".

Coverage: I read 8 papers in depth (full text or targeted sections): SimLife, WorldLines, ReMEmbR, HUMEMBR, Perpetua*/PredictiveGraphs, Ecrom, MemDerive, EMem-Bench. For GEMS, EgoLife, and Sequential EQA I read targeted sections. Everything else is read at abstract level.

---

## 1. Comparison table (most relevant first)

| Paper (year) | Area | Real or sim imagery | Horizon | How GT is built | Q/task types relevant to us | Size | Controls/baselines | Metric | Rel. |
|---|---|---|---|---|---|---|---|---|---|
| **SimLife / SimLife-BP** (2026) | 1/2 | Sims 4 rendered egocentric video | ~38.6 in-game days/episode | Programmatic: a latent if-then rule (e.g. "Mon/Wed/Fri", "day after X") is specified first, and video is assembled from pre-recorded days so it provably shows the rule | Direct prediction, counterfactual, noisy counterfactual, inverse; 3 hint levels; pattern shift (P1/P2/Hist) | 106 episodes, 15.5 h avg, 1,439 QA | Frequency, last-day, GT-rule, and hypothesis-elimination baselines; human study; Mann-Whitney tests | Binary MC acc, balanced acc, Brier, Spearman corr. of per-day P(yes) trajectories vs baselines | 5 |
| **HUMEMBR / PersonEQA** (2026) | 1/2 | **Real** Spot robot, real office | 20 days, ~31 h | Derived from the recorded dataset (construction not clearly described) | Spatial, time, duration, binary, descriptive, person ID; multi-day | 200 Qs, 13k+ images | Full-context LLM over all captions (1 seed vs 3 for method) | Thresholded: 5 m, ±5 min; exact; LLM-graded descriptive | 5 |
| **Perpetua* / PredictiveGraphs** (RA-L 2026) | 2 | Sim + **real lab** (bi-hourly for 3 weeks) | 1 month train / 1 week test (sim); 3 weeks (real) | Simulator receptacle truth; real lab observations | Future object location / persistence; navigation to predicted location; correct-absence | 15 ProcTHOR scenes + 8-object sim + 3-room real lab (21 objects, 28 receptacles) | Last-seen (ConceptGraphs), +LLM, +LLM+history, HOMER, FlowMaps, FreMEn; oracle prior; privileged vs noisy perception; distribution shift ("long weekend") | MAE, balanced acc, F1; SR/SPL/absence rate | 5 |
| **Patel & Chernova, HOMER** (CoRL 2022) | 2 | Simulated households | 50+ days, 5 households | Simulated routine-driven object movements | Predict where objects will be | 5 households | "Leading baseline" (unnamed on abs page) | Correct/wrong predicted objects | 5 |
| **ReMEmbR / NaVQA** (2024) | 1 | **Real** robot video (CODa) | ≤ ~20 min clips | Human experts (5) wrote Q/A | Spatial (xy), point-in-time, duration, yes/no, descriptive | 210 Qs, 7 sequences | Captions-in-context LLM; multi-frame VLM; ablations (1 retrieval call, caption rate, captioner size) | Thresholded (15 m, 2 min), binary acc via LLM judge | 5 |
| **WorldLines / ObsMem** (2026) | 1/4 | Text traces grounded in Habitat/HSSD (evaluation is on structured logs, not images) | Multi-day | Programmatic: LLM director/actor plus a deterministic executor; cutoff, GT, and evidence chain are computed; LLM only rewrites the wording; manual verification | State single/multi-hop, temporal, routine, preference, hidden-until-observed; planning | 310 QA + 21 plans | Mem0, A-mem, MemoryOS, GraphMem; equal top-5 context cap; component ablations | GPT-4o judge 0-3 (validated: 80 outputs, 5 annotators, Fleiss κ=.71, 87.5% agreement); Session Any@5, Event R@5 | 4 |
| **GEMS** Gaussian Episodic Memory (2026) | 1/5 | **Real** (3 envs × 4 visits) + Habitat HSSD | Multi-visit | Human-expert verified changes and questions | Counting, movement/presence, state change, static, **negative / false premise** (30.7%) | 244 real + 229 synthetic QA | **Blind Qwen3.5** lower bound; ReMEmbR, DAAAM, STaR; all-images upper bound | LLM judge 1-5 | 4 |
| **EMem-Bench** (2026) | 1 | AI2-THOR / ProcTHOR | Long interaction histories | Programmatic success; simulator moves objects after they are observed; PDDL distractor trajectories; manual review | Passive observation, **dynamic tracking**, interaction failure, experience generalization | 2,554 episodes | Full-context, expanded visual history, 4 memory systems, ablations | Success rate, Error Recurrence Rate | 4 |
| **MemDerive** (2026) | 4 | Text | Evolving event logs | Symbolic events + Datalog rules; a reference evaluator computes exact gold, derivation DAG, minimal witness | Temporal version selection, aggregation/counting, negation, **answerable / justified-zero / unknown** | 1,503 Qs, 4,692 events | **Closed-book, full-context, oracle (support only)**, BM25, dense, 4 memory systems | Exact; answerability acc; citation F1; stale-answer rate | 4 |
| **OpenEQA** (CVPR 2024) | 1 | Real scans/videos (ScanNet, HM3D) | Short episodes | Human-written Qs and As | 7 categories incl. spatial understanding, object state, localization | 1,600+ Qs, 180+ envs | **Blind LLM**, Socratic caption→LLM, VLMs, human | LLM-Match (validated vs humans) | 4 |
| **LongMemEval** (ICLR 2025) | 4 | Text chat histories | Long multi-session | Constructed histories | Info extraction, multi-session, **temporal**, knowledge update, **abstention** | 500 Qs | Long-context and RAG variants | LLM judge (validation unverified) | 4 |
| **Ecrom** retrospective OV memory (2026) | 2 | Habitat HM3D + real Stretch 3 office | 20 traversals/home | Hidden placement distribution per object; routes sampled independently of placements | Where an object usually is (stationary prevalence); search | 10 homes, 79,741 frames; real 15 trials | Detection count, visit frequency, opportunity-normalized count, **latest-state**, persistence filter, no-memory | AP, AUROC, NLL; SR/SPL | 4 |
| **EgoLife / EgoLifeQA** (2025) | 1 | Real egocentric, 6 people, 1 week | ~266-300 h | GPT-4o generated candidates → human filtering, human-written distractors | EntityLog, EventRecall, **HabitInsight**, RelationMap, TaskMaster | 3,000 MCQ | No blind baseline reported | MC accuracy | 4 |
| **Predictive Red Teaming** (2025) | 3 | Real robot images, generatively edited | n/a | Edits of nominal observations; validated against hardware | Predict policy success under 12 off-nominal conditions | 500+ hardware trials | Real-world rollouts as ground truth for the edit-based prediction | Predicted vs real success (<0.19 abs diff) | 4 |
| **Sequential EQA** "Beyond Episodic Evaluation" (2026) | 1 | OpenEQA scenes + **real Unitree Go2** | Within scene | OpenEQA GT | Same-scene sequential questions with persistent memory | Per scene 10-13 Qs; tiny real trials | No-memory (reset) vs memory | SR, memory advantage | 3 |
| **EgoMonth** (2026) | 1 | Real egocentric, 20 people | 20-120 days | Human-crafted MCQ | 14 tasks (schema consolidation, episodic indexing, cascading reasoning) | 1,443 MCQ, 300+ h | Human baseline 94.2% | MC acc | 3 |
| **EGOSTREAM** (2026) | 1 | Egocentric streaming | Streaming | Curated; **Answer Validity Window** | Detail, spatial, temporal, event, social, causal, prospective | 2,250 Qs → 8,528 evals | Memory mechanisms | Acc | 3 |
| **LT-Mem / LT-VQA** (IROS 2026) | 1/5 | Multi-session recordings (real vs sim not stated in abstract) | Multi-session | Persistent identity annotations | Longitudinal object-centric temporal QA | ? | Baselines (unspecified in abstract) | ? | 3 |
| **Where Did I Leave My Glasses?** (RA-L 2026) | 2/5 | Real, 3 environments | Semi-static | Real map changes | Object search under stationarity model | – | Random/patrol search, SOTA objnav | SR, efficiency, ~95% change detection | 3 |
| **The Change You Want to See** (WACV 2023) | 3/5 | Real images + synthetic changes | Pairs | Synthetic changes built from segmentation datasets (inpainting removal; unverified) | Change localization | 4 eval sets | – | AP | 3 |
| **Counterfactual physical-consistency benchmark** (2026) | 3 | Rendered (Mitsuba 3) counterfactual violations | – | Renderer-supplied masks/labels | Detect/locate shadow, reflection, support, occlusion violations | 5,500 imgs, 500 families | Intervention-shift split | Macro-F1 (64→41 under shift) | 3 |
| **ROSIE** (2023) | 3 | Real robot images + diffusion inpainting | – | Inpainted objects/distractors | Training data augmentation (and success detection) | – | – | Policy success | 3 |
| **LoCoMo** (2024) | 4 | Text + shared images | Up to 35 sessions | LLM agents grounded in event graphs + human edit | QA (incl. temporal), event summarization | ~300 turns/conv | RAG, long-context, human | F1 / judge | 3 |
| **Judging the Judges** (2024) | method | – | – | – | LLM-judge alignment | 13 judges | Human agreement | κ-style, not % agreement | 3 |
| **Adding Error Bars to Evals** (2024) | method | – | – | – | Statistics for evals | – | – | CIs, paired diffs, planning | 3 |
| **EgoLife-adjacent: HourVideo** (NeurIPS D&B 2024) | 1 | Real Ego4D | 20-120 min | Human/LLM-assisted MCQ | Summarization, perception, spatial/temporal/predictive/causal/counterfactual reasoning, navigation | 500 videos, 12,976 MCQ | Human experts 85.0% | 5-way MC | 2 |
| **3D-Mem** (2024/25) | 1 | Habitat | Exploration | Benchmark GT | Exploration + EQA with memory snapshots | – | – | – | 2 |
| **KARMA** (2024) | 1 | Simulated household | Long task sequences | Simulator | Long/short-term memory for household tasks | – | – | Success/efficiency | 2 |
| **GenAug** (2023) | 3 | Real + generated | – | – | Training augmentation | – | – | +40% generalization | 2 |
| **SceneDiff** (2025) | 5 | Real multiview captures | Pairs | Dense instance annotations (process not described in abstract) | Add/remove/move detection | 350 video pairs | – | AP | 2 |
| **Khronos** (RSS 2024) | 5 | Sim + real | Long-term | – | Spatio-temporal metric-semantic SLAM, change detection | – | Baselines | Multiple | 2 |
| **Housekeep** (2022) | 2 | Habitat | – | Human placement preferences | Tidying by commonsense | 1,799 objects, 268 categories, 585 placements, 105 rooms | – | Rearrangement success | 2 |
| **Test of Time** (2024) | 4 | Text, synthetic | – | Synthetic (to avoid leakage) | Temporal logic / arithmetic | – | Fact-order, problem-size ablations | Acc | 2 |

---

## 2. Per-paper notes

### Area 1: Long-horizon embodied and egocentric memory QA

**ReMEmbR: Building and Reasoning Over Long-Horizon Spatio-Temporal Memory for Robot Navigation** (Anwar et al., NVIDIA/USC/UT Austin, 2024). https://www.alphaxiv.org/abs/2409.13682, project https://nvidia-ai-iot.github.io/remembr
- *System:* VILA captions over 3-s windows, embedded (mxbai) and stored with position and time in a vector DB. An LLM agent calls text, position, and time retrieval in up to 3 iterations and returns structured JSON (text, xy, time, duration). This is almost exactly our tool-using agent, minus image viewing.
- *GT:* NaVQA on the CODa campus dataset (Husky robot). 7 of 23 sequences (15-30 min) were subsampled into short (<2 min), medium (2-7 min) and long (>7 min) clips. 5 robot experts wrote 210 questions.
- *Types:* yes/no 32%, point-in-time 14%, duration 4%, spatial position 34%, descriptive 16%.
- *Metrics:* spatial correct if <15 m, temporal correct if <2 min; descriptive scored by an LLM. These are unified into "Overall Correctness".
- *Controls:* all captions in context (GPT-4o); multi-frame VLM at 2 FPS (fails on longer clips); ablations on retrieval iterations, caption rate, and captioner size; 3 seeds for the method, 1 for baselines. Std ≈ 0.5 everywhere.
- *Findings:* overall correctness 0.72 / 0.56 / 0.61 (short / medium / long). One retrieval call loses 5-11 points. Open-source LLMs fail mostly on the temporal/spatial arithmetic. In deployment, a captioner error ("silver machine" for a water fountain) became a wrong goal, i.e. perception error propagates.
- *Relevance:* the standard system comparison. It has no multi-day horizon, no routines, no prediction questions, and no blind baseline.

**HUMEMBR: Learning Human Routines for Predictive Embodied Navigation** (Kiel/George Mason, Jun 2026). https://www.alphaxiv.org/abs/2606.30404
- *Data:* a real Spot robot in a real office (136 GraphNav waypoints) over 20 days, ~31 h and 13k+ images, with unscripted human routines (COBD dataset). Frames are filtered by embedding similarity, captioned by Qwen-3-VL-235B, and tagged with pose and time. People are re-identified (face + body) and clustered.
- *Agent tools:* semantic observations, waypoint history, person history, persons-per-day, daily person summary, navigate.
- *Benchmark:* PersonEQA, 200 Qs in six answer types, spanning hours to days. The paper does not clearly describe how GT was built.
- *Metrics:* within 5 m, ±5 min, exact match, LLM-graded descriptive.
- *Baseline:* full-context LLM over all captions, 1 seed (the method used 3). No frequency or last-seen baseline.
- *Findings:* Gemini 3 Flash 75.4% vs 67.3% for full context, with about 83% fewer tokens. Spatial 92.3% vs 34.6%. The full-context baseline is better on person ID and time questions.
- *Relevance:* the **closest real-robot system**: real site, multi-day, caption memory plus aggregate tools. But the routines are uncontrolled, so a latent schedule cannot be scored against known truth.

**SimLife: Pattern Understanding for Long-Horizon Human-Agent Partnership** (U. Michigan, Sep 2026). https://www.alphaxiv.org/abs/2609.19610, project https://roihn.github.io/SimLife
- *GT:* inverts record-then-annotate. A latent rule is specified first. Temporal conditions include `every_selected_weekday` ("Mon/Wed/Fri"), `repeat_every_other`, and `on_date`; activity-based conditions include "right after X". The rules are deterministic once their conditions hold. Video chains are assembled from a pool of pre-recorded Sims days, and each day gets a "Day Condition Set" truth table.
- *Tasks:* groups of 4 binary questions: direct prediction, counterfactual, noisy counterfactual (an irrelevant cue is added), and inverse (abduction). There are 3 hint levels. **Query points are chosen to cover every combination of conditions, so a partial heuristic cannot score well.** Hypothesis elimination is run at insertion time to guarantee the label is unique given the evidence seen so far.
- *Size:* 106 episodes, avg 15.49 h and 38.57 in-game days, 1,439 QA.
- *Controls:* frequency-based, last-day-based, GT-rule, and hypothesis-elimination reference baselines. Human study (194×3 judgments with a calendar UI). Per-day P(yes) trajectories, Brier score, and Spearman correlation of each model's trajectory with each baseline. Mann-Whitney tests.
- *Findings:*
  - Language-only accuracy: Qwen3.5-35B 59.7, Gemini-3-flash 74.0. For comparison: frequency baseline 73.0, hypothesis elimination 88.7, humans 84.5.
  - Models' trajectories correlate best with the **frequency baseline**: "rely on frequency-based heuristics rather than if-then reasoning".
  - After a pattern shift, P1 > Hist > P2. The gap is up to 25.6 points (p<.001): models can identify a schedule but do not update it.
  - "Hist" (asking about the old pattern) is inflated by a verbatim-context shortcut.
  - Failure modes: misattribution to another person, "today" treated as yesterday (Qwen on 26/29 days), and an **empty log treated as evidence of absence**.
  - Video and agent pipelines (VideoTree, M3-Agent) score about 48-61% on binary questions, near chance.
- *Relevance:* **closest in question design and analysis.** It reports the same "frequency/recency over rule" failure we see, and gives the baseline ladder we lack. Rendered imagery, not real.

**WorldLines: Benchmarking and Modeling Long-Horizon Stateful Embodied Agents** (HKUST(GZ)/Knowin, Jun 2026). https://www.alphaxiv.org/abs/2606.18847
- *GT:* Habitat/HSSD scenes. An LLM director/actor proposes events and a deterministic executor validates affordances and computes observer sets (visibility). Cutoff, gold, and evidence chain are computed programmatically; the LLM only rewrites the wording. Manual checks: answerable before the cutoff, entailed by the evidence, and no hidden state required.
- *Types:* StateMultiHop (145), StateSingleHop (100), Temporal (65), routines, preferences, and a "hidden-until-observed" subset.
- *Controls:* 4 memory systems under an equal top-5 context cap; ablations.
- *Metrics:* a GPT-4o judge on a 0-3 rubric, validated on 80 outputs by 5 annotators (Fleiss κ=0.71, 87.5% agreement with majority, Spearman 0.82). Also judge-independent Session Any@5 and **Event R@5**.
- *Findings:* systems retrieve the right session but miss the exact state-changing event. Flat memory "retrieves the salient routine but misses the anomalous state update". Belief tracking matters for hidden-until-observed questions, though n=6.
- *Relevance:* a methodology template for programmatic gold plus evidence recall plus judge validation. Its world is text-only.

**GEMS: Gaussian Episodic Memory for Long-Term Spatiotemporal Reasoning** (Stuttgart, Oct 2026). https://www.alphaxiv.org/abs/2610.33158
- *Data:* real (3 environments × 4 visits, RealSense) with 244 QA, plus Habitat HSSD (12 scenes) with 229 QA and 97 annotated object changes. A human expert verified all changes and questions.
- *Categories:* counting 9.1%, movement/presence 22.8%, state change 20.5%, static 16.9%, **negative** 30.7% (false premise or a change that did not happen).
- *Baselines:* **blind Qwen3.5 lower bound**, ReMEmbR, DAAAM, Mind Palace, STaR, and an all-images upper bound. LLM judge 1-5.
- *Findings:* 60.9% real / 71.0% synthetic vs 44.8 / 35.5 for STaR. Removing novel-view-synthesis tools costs 6.6 points.
- *Relevance:* standard practice it shows: a blind floor, an all-evidence ceiling, and a large share of negative questions.

**EmbodiedMemory-Bench (EMem-Bench)** (ZJU, Sep 2026). https://www.alphaxiv.org/abs/2609.28236
- *Setup:* AI2-THOR/ProcTHOR, 2,554 episodes. The Dynamic Tracking family (1,052 episodes) moves objects after they are observed. Distractor trajectories are inserted by a PDDL planner, and automated checks confirm the decisive evidence is in the history and not in the distractors.
- *Metrics:* success rate plus **Error Recurrence Rate** (counts repeated memory-dependent errors such as stale locations).
- *Findings:* Dynamic Tracking is hardest (GPT-5.4-mini full-context 25.8% SR). Most errors come from failing to *replace outdated state*, not from failing to retain it. Adding historical images *lowers* SR from 36.6 to 26.2.

**OpenEQA: Embodied Question Answering in the Era of Foundation Models** (Majumdar et al., Meta, CVPR 2024). https://open-eqa.github.io/
- 1,600+ human-written questions over 180+ real environments; episodic-memory (EM-EQA) and active (A-EQA) settings. LLM-Match scoring correlates strongly with humans (a double-blind study per the paper; I did not verify the exact coefficient).
- GPT-4V scores 48.5 vs 85.9 for humans. **Blind text-only LLMs are a standard baseline**, and on spatial-understanding questions VLMs are "nearly blind". This is the canonical argument for reporting a question-only floor.

**EgoLife: Towards Egocentric Life Assistant** (NTU et al., 2025; CVPR 2025 believed). https://www.alphaxiv.org/abs/2503.03803
- 6 people over 1 week (~266-300 h). EgoLifeQA: GPT-4o generated ~100k candidates per person, humans filtered them to 500 per person and wrote distractors; 3,000 MCQ in total.
- **HabitInsight** scores range 27.9 (EgoGPT) to 45.9 (Gemini-1.5-Pro), likely with 4 options and 25% chance (unverified). No blind baseline is reported. EgoRAG mainly helps when the evidence span is over 2 h.
- *Relevance:* the "habit" questions are the closest egocentric analogue, but their GT is LLM-proposed and human-filtered, not a known latent rule.

**Beyond Episodic Evaluation: Memory Architectural Bottlenecks in Sequential EQA** (UMD/UT/UIUC, Jul 2026). https://www.alphaxiv.org/abs/2607.21571
- Questions in one scene are asked in sequence, with memory either persisted or reset. Uses OpenEQA scenes and a **Unitree Go2** for real trials.
- Scenes are static. 3D-Mem gains 33 points from persisted memory; the others gain about 1-3. The authors warn that lower navigation cost can come from premature stopping. The real-robot trials are very small.

**EgoMonth** (2026). https://www.alphaxiv.org/abs/2608.13113. 20 participants over 20-120 days, 300+ h, 1,443 human-crafted MCQ in 14 tasks. Gemini 2.5 Pro 71.8% vs human 94.2%. Some spatial tasks are at or below chance. Conclusion: MLLMs are "lossy summarizers rather than faithful memorizers".

**EGOSTREAM** (Catania, 2026). https://www.alphaxiv.org/abs/2605.31557. 2,250 curated Qs expanded to 8,528 evaluations using an **Answer Validity Window**: the time span over which an answer remains valid as the scene changes. Conceptually the same as our "gold is what memory supports at query time".

**HourVideo** (Stanford, NeurIPS 2024 D&B). https://www.alphaxiv.org/abs/2411.04998. 500 Ego4D videos (20-120 min), 12,976 five-way MCQ including predictive and counterfactual reasoning. Gemini 1.5 Pro 37.3% vs experts 85.0%.

**LT-Mem / LT-VQA** (DGIST, IROS 2026). https://www.alphaxiv.org/abs/2608.19059. Multi-session SLAM backbone, a volatility-aware overwrite/hold/multi-hypothesis policy, and Live/Delta/Meta memories. The LT-VQA temporal QA set has persistent identity annotations. The abstract does not describe the data source.

**3D-Mem** (2024). https://www.alphaxiv.org/abs/2411.17735. Memory and frontier snapshots for exploration plus EQA. Abstract-level only.

**KARMA** (2024). https://www.alphaxiv.org/abs/2409.14908. Long- and short-term memory for long household task sequences in simulation. Abstract-level only.

### Area 2: Object routines and spatio-temporal object prediction

**Proactive Robot Assistance via Spatio-Temporal Object Modeling** (Patel & Chernova, CoRL 2022, PMLR 205). https://arxiv.org/abs/2211.15501
- HOMER: Household Object Movements from Everyday Routines, 50+ days across 5 simulated households. A generative GNN predicts object arrangements over time: +11.1% correctly predicted objects and −11.5% wrongly predicted vs the best baseline.
- HOMER is the standard routine dataset and is reused as a baseline by Perpetua*. Its routine generation process is not described on the abstract page (I believe it was built from human-provided activity schedules; unverified).

**Predictive Spatio-Temporal Scene Graphs for Semi-Static Scenes / Perpetua*** (Montreal/Mila, RA-L 2026). https://www.alphaxiv.org/abs/2605.00121
- *Model:* per object-receptacle persistence and emergence filters, combined with a periodic prior (FreMEn Fourier) or an LLM-generated commonsense schedule via tempered Bayesian model averaging, plus a forgetting factor.
- *Data:* an 8-object sim (1 month train, 1 week test, with a "long weekend" distribution shift); 15 ProcTHOR scenes updated hourly for 4 weeks; and a **real lab (3 rooms, 28 receptacles, 21 objects) observed bi-hourly for 3 weeks**.
- *Baselines:* last-seen (ConceptGraphs), +LLM, +LLM+history, HOMER, FlowMaps, FreMEn; an oracle prior; privileged vs noisy perception.
- *Findings:* only Perpetua* adapts to the shift. It is the closest work on **predicting routine object presence from real repeated observation**, but it uses no LLM agent and no natural-language QA.

**Retrospective Open-Vocabulary Memory for Long-Term Object Search (Ecrom)** (NUS, Sep 2026). https://www.alphaxiv.org/abs/2610.00330
- *Data:* Habitat HM3D (10 homes × 20 traversals, 79,741 frames). Each object has a hidden placement distribution that is resampled per traversal. **Routes are sampled independently of placements**, which removes any observation-placement confound. Real Stretch 3 robot: 15 trials.
- *Model:* a **censored observation model**: "observation opportunity" (the fraction of a surface actually seen) is separated from presence, so an unobserved episode carries no information. This is the formal version of our "unknown" and dropped-frame logic.
- *Baselines:* count, frequency, opportunity-normalized count, latest-state, persistence filter, no-memory.
- *Findings:* AP 0.216 vs 0.171; real success 14/15 vs 10-11/15. Assumes stationary prevalence, with no time-of-day or weekday structure.

**Where Did I Leave My Glasses?** (Toronto/TUM, RA-L 2026). https://arxiv.org/abs/2509.19851. A probabilistic model of each object instance's stationarity, used for semi-static exploration with LLM priors. Detects about 95% of map changes in 3 real environments and is >29% more efficient than random or patrol search.

**Housekeep** (2022). https://arxiv.org/abs/2205.10712. Human placement preferences (1,799 objects, 268 categories, 585 placements, 105 rooms). A "where things belong" prior rather than a time routine.

Also seen but not read in depth: FlowMaps (2606.20209), HOMER-adjacent proactive-assistance work (2606.08458), ECHO (2610.10438).

### Area 3: Generative editing or insertion as controlled ground truth for evaluation

**Predictive Red Teaming (RoboART)** (GDM/Princeton, 2025). https://arxiv.org/abs/2502.06575
- Edits nominal robot observations (lighting, distractors, object positions) to **predict** a policy's success under 12 off-nominal conditions, and validates the predictions against 500+ hardware trials (mean absolute error <0.19 between predicted and real success).
- *Key precedent:* edited-image evaluation was **validated against real outcomes**. We have no equivalent check that edited frames are perceived the way real objects would be.

**The Change You Want to See** (Sachdeva & Zisserman, WACV 2023). https://www.alphaxiv.org/abs/2209.14341, follow-up in 3D https://www.alphaxiv.org/abs/2308.10417. Builds large change-detection data from segmentation benchmarks (I recall inpainting-based object removal on COCO; unverified) and evaluates on synthetic and real change sets. The standard precedent for synthetic changes as GT.

**Do Vision Models Learn Physical Constraints or Rendering Shortcuts?** (2026, NeurIPS-W). https://www.alphaxiv.org/abs/2610.09205. 5,500 rendered counterfactual violations (shadow, reflection, support, occlusion). Macro-F1 drops from 64.0 to 40.8 under intervention shift: **models learn construction cues**. This is the threat for us: edited objects may be identifiable as edits (missing shadow or contact cues) by the describer VLM or by the agent when it views images.

**ROSIE** (Google, 2023; RSS 2023 believed). https://arxiv.org/abs/2302.11550. Text-guided inpainting of unseen objects and distractors into real robot data, used to *train* policies and success detectors.

**GenAug** (UW/Meta, 2023). https://arxiv.org/abs/2302.06671. Generative augmentation for training (+40% generalization). Both ROSIE and GenAug show diffusion insertion works on real robot frames, but **neither uses it for evaluation GT**.

**SceneDiff** (UIUC/Meta, 2025). https://www.alphaxiv.org/abs/2512.16908. 350 real multiview video pairs with add/remove/move instance annotations. The real-change contrast to synthetic insertion.

My search for benchmarks that use generative editing to inject objects into *real robot or egocentric memory streams* for memory-QA GT found nothing (alphaXiv search with several phrasings). That is the main novelty claim, but it rests on a negative search and should be stated cautiously.

### Area 4: LLM long-term memory and temporal reasoning

**LongMemEval** (Wu et al., ICLR 2025). https://arxiv.org/abs/2410.10813. 500 Qs over five abilities: extraction, multi-session reasoning, **temporal reasoning**, **knowledge update**, **abstention**. Accuracy drops about 30% across sustained interactions. Proposed fixes include time-aware query expansion. Relevant to our "unknown" questions (abstention) and to "is it there today" (knowledge update vs stale fact).

**LoCoMo** (Maharana et al., 2024). https://arxiv.org/abs/2402.17753. LLM-agent conversations grounded in temporal event graphs and human-edited (~300 turns, up to 35 sessions). Long-range temporal and causal dynamics are hard; RAG and long-context models trail humans.

**MemDerive** (NUS/SJTU, Oct 2026). https://www.alphaxiv.org/abs/2610.25373
- Exact gold from symbolic rules. Queries are labeled **answerable / justified-zero / unknown**, and counts are answerable only if the record declares the collection complete.
- Reference ladder: closed-book, BM25, full-context 79.8%, oracle-support 96.0%. Memory systems score 30-48%.
- Aggregation is the hardest family. Accuracy falls sharply with evidence age (Mem0 83%→26%). Implicit changes are refreshed only 41% of the time.
- Failure taxonomy: ungathered / unretrievable / misderived. This matches our "found the pattern when asked directly but did not use it for prediction" observation ("ungathered").

**Test of Time** (Google, 2024). https://arxiv.org/abs/2406.09170. Synthetic temporal-reasoning sets, used to avoid leakage; ablates fact order and problem size.

**Judging the Judges** (2024). https://arxiv.org/abs/2406.12624. Only the largest judges approach human alignment. Percent agreement hides large score differences, so report κ-type metrics. Judges tend toward leniency.

**Adding Error Bars to Evals** (Miller, 2024). https://arxiv.org/abs/2411.00640. Treat an eval as an experiment: report standard errors, compute paired model differences, and plan sample size.

### Area 5: Long-term change detection in mapping (brief)

**Khronos** (MIT, RSS 2024). https://arxiv.org/abs/2402.13817. Unified spatio-temporal metric-semantic SLAM covering short-term dynamics and long-term change. LT-Mem, GEMS, Where-did-I-leave-my-glasses, and SceneDiff above are the 2025-26 object-level descendants. Relevance to us is mainly framing: "semi-static" objects, persistence and volatility, and absence of observation vs observed absence.

---

## 3. Critical comparison

### 3.1 What is novel in our setup
1. **Known latent routine + real perception.** SimLife and WorldLines have programmatic routine GT but rendered or text-only worlds. HUMEMBR, EgoLife, EgoMonth, and Perpetua's real lab have real perception but no latent rule known at QA time (HUMEMBR, EgoLife) or no language agent (Perpetua). Inserting routine objects into real patrol frames sits in between, and I found no prior benchmark doing it for memory QA.
2. **Landmark-relative insertion with verifier-gated retry/drop.** Placement is relative to a static landmark rather than an unreliable pose, and frames where the landmark is ambiguous are dropped. This is a principled way to keep GT consistent with what a frame can show. Closest analogues: Ecrom's observation opportunity and WorldLines' observer gating.
3. **Memory-supported gold**, not world truth. Equivalent to WorldLines' "answerable before cutoff" check, EGOSTREAM's answer validity window, and MemDerive's answerable / justified-zero / unknown labels. This is good practice we already follow.
4. **Mixed routine families**: a periodic weekday rule (backpack), a transient object with a lifetime (box), a step change (toolbox), and an exogenous covariate (umbrella/rain). This maps closely onto SimLife's temporal and activity conditions. Ours adds object lifetime/duration and a non-periodic step change.
5. **Agent never told about the insertion**, and it can view images. Most egocentric and embodied benchmarks are MCQ over video. Ours is an open tool-using agent, which is more realistic and harder to score.

### 3.2 What is weaker than the literature
| Issue | What the literature does | Our status |
|---|---|---|
| **No floor baselines** | OpenEQA and GEMS: blind LLM. MemDerive: closed-book. Sequential EQA: no-memory reset. | None. "Will the box be there tomorrow at noon" may be guessable from priors ("deliveries get taken away"). |
| **No statistical reference baselines** | SimLife: frequency, last-day, hypothesis elimination, GT rule. Ecrom: latest-state, frequency, opportunity-normalized. Perpetua: last-seen, FreMEn. | Our claim that models "predict from recency" is qualitative. It should be shown as higher agreement with a last-seen baseline than with a weekday-frequency baseline (SimLife's Spearman method). |
| **Perception vs reasoning not separated** | MemDerive oracle-support and full-context; WorldLines Event R@5; Perpetua privileged vs noisy perception; GEMS all-images ceiling. | Unknown how often Qwen3.6 descriptions mention inserted objects, and whether failures come from description misses, retrieval misses, or inference. |
| **Sample size / power** | SimLife 1,439 QA with significance tests; WorldLines 310; even ReMEmbR 210 with 3 seeds. | 9 questions, 1 world, apparently 1 run. With n=9 a 95% CI on accuracy is about ±30 points. Sonnet vs Qwen differences are not interpretable. |
| **Programmatic gold and templates** | WorldLines and MemDerive: gold computed and the LLM only rephrases. SimLife: query points chosen to cover the condition truth table. | Hand-written questions and gold. Risk of picking questions after seeing failures; no coverage of condition combinations (e.g. predicting a Tuesday vs a Wednesday; just after a box day vs not). |
| **Judge validation** | WorldLines: κ=.71 across 5 annotators and judge agreement reported. Judging the Judges: report κ, not % agreement. ReMEmbR: thresholded numeric answers. | An LLM grader and hand grades exist, but no agreement statistic. Structured answers (day sets, yes/no/unknown, hours) would allow exact scoring and remove most of the judge risk. |
| **Edit-artifact shortcut** | Counterfactual-physics benchmark: models learn construction cues. Predictive Red Teaming: validates edits against real outcomes. | The verifier checks placement and scale, but not whether the describer or agent can tell an edit from a real object. Also unknown: whether descriptions of edited frames differ systematically (e.g. "a backpack that appears pasted"). |
| **Look-alike distractors** | EMem-Bench: distractor trajectories with automated checks that the decisive evidence is unique. MemDerive: distractor records. | Real boxes on the cabinet confused with inserted boxes. That is an uncontrolled distractor, interesting but currently a confound. Make it a controlled factor. |
| **Pattern change** | SimLife P1/P2/Hist with significance tests; Perpetua "long weekend" shift. | One world-level week-over-week question, which failed. Not designed as a controlled shift. |
| **Absence of observation** | Ecrom's censored model; WorldLines hidden-until-observed; SimLife's "empty log = absence" failure. | "Unknown" questions are handled well. Good, but there are few of them, and no matched control where the landmark *was* seen and the object was absent. |

### 3.3 Threats to validity, ranked
1. **Prior-guessability**: no blind or no-memory floor (OpenEQA's main lesson).
2. **Small n / single world / single seed**: no CIs, and the model comparison is anecdotal.
3. **Perception confound**: the VLM describer's recall of inserted objects caps everything, and the look-alike real boxes add noise. Without an oracle-text condition you cannot say "reasoning failure".
4. **Editing artifacts as cues** (in either direction). Edits may be over-salient ("a bright red backpack") or under-described.
5. **Researcher degrees of freedom**: question wording and gold written after building the world, and graded by the same people. Pre-register the templates and gold rules.
6. **Judge reliability**: unmeasured.
7. **Session-identity confound**: the same real sessions are replayed on multiple simulated days. If session X always maps to Mondays, real objects visible in that session co-vary with the day of week. Counterbalance the session-to-day assignment.
8. **Temporal grounding**: SimLife found models treating "today" as yesterday. Check that the agent's notion of "now" is correct, e.g. log which date it resolves "today" to.

---

## 4. Recommended experiments for the next ~10 hours (existing infrastructure, no new robot data)

Ranked by information gained per hour.

**R1. Baseline ladder on the existing world (≈2-3 h).** For the same 9 questions plus R2's bank, run:
- (a) **Blind**: question + current simulated date/time, no tools.
- (b) **Programmatic statistical baselines** computed from the memory log of when each landmark was observed and the object present or absent:
  - last-seen state;
  - weekday-frequency (P(present | weekday) from past weeks);
  - hypothesis elimination over a small rule class: {weekday sets, appears-once-and-stays, present-until-next-morning, covariate rain};
  - GT rule.
- (c) **Oracle-text memory**: replace VLM descriptions of landmark frames with a gold one-liner ("grey couch: backpack present / absent").
- (d) Current agent with VLM text.
- (e) Optionally, current agent with image viewing disabled.

*Shows:* (a) gives the prior floor. (b) lets you quantify "predicts from recency" as agreement with last-seen vs hypothesis elimination (SimLife-style correlation). (c)-(d) separate perception from reasoning (MemDerive and Perpetua style). If the oracle-text agent still predicts from recency, the failure is in reasoning, which is the more interesting finding.

**R2. Templated, pre-registered question bank with structured answers (≈2 h to build, then automatic).**
- Write templates for every existing type: weekly pattern, current state/anomaly, prediction at (day, time), duration, since-when, unknown, week-over-week. Compute gold programmatically from the insertion log plus the landmark-visibility log, applying the "memory supports" rule.
- Choose query times to **cover the condition truth table**: each weekday; on and off pattern days; before and after the toolbox appears; rainy and dry days; the morning after a box day. This follows SimLife.
- Require JSON answers (`{"days":[...]}`, `yes/no/unknown`, hours) and score exactly. Use the LLM grader only for free-text rationales, and report its κ against your hand grades on the 9 original questions plus ~40 sampled ones.
- Freeze templates and gold rules in a file before running. Target 150-300 questions; that brings a 95% CI to roughly ±6-8 points.

*Shows:* turns anecdotes into per-type accuracies with CIs, and gives a paired Sonnet vs Qwen3.8 comparison (McNemar).

**R3. Many worlds by re-sampling, mostly without new edits (≈2-3 h).** You already have edited and unedited versions of the landmark frames. Generate N=5-10 worlds by:
- permuting which real session plays on which simulated slot;
- changing the schedule (backpack Tue/Thu/Sat instead of Mon/Wed/Fri; the toolbox appearing on a different day);
- swapping which object follows which routine where an edit for that landmark already exists.

Only frames whose required state lacks an edit need new Qwen-Image-Edit runs plus verifier calls. *Shows:* robustness across worlds, removes the session-day confound (threat 7), and allows clustered SEs by world (Miller).

**R4. Perception audit of the memory (≈1 h, cheap, run first).** For every landmark-visible frame, compute from the blind VLM descriptions:
- recall of the inserted object in edited frames;
- false-mention rate in unedited frames;
- the rate at which real look-alike boxes are described as "box by podium".

Also ask a separate VLM pass "does this image look digitally edited? where?" on matched edited and unedited frames. *Shows:* the perception ceiling, whether look-alikes are a describer problem or an agent problem, and whether edits are detectable (artifact-shortcut threat). Report this next to the Sonnet verifier's pass rate.

**R5. Controlled pattern shift (≈1-2 h, uses R3 machinery).** Worlds where the backpack moves from Mon/Wed/Fri in week 1 to Tue/Thu in week 2, with questions for P1 (old pattern), P2 (current), Hist ("which days in the first week"), and prediction. *Shows:* whether our week-over-week failure is SimLife's update failure, and whether the agent's recency habit actually *helps* after a shift. That second case is a clean dissociation: recency wins after a shift and loses on a stable pattern.

**R6. Controlled look-alike distractor (≈1 h).** Insert a second box (non-routine, random days) at a *different* landmark, or tag existing real boxes as distractors. Compare accuracy with and without distractor frames (EMem-Bench and MemDerive distractor style). *Shows:* whether confusion is driven by retrieval (text search for "box") or by inference.

**R7. Evidence-recall logging (≈30 min, piggybacks on everything).** Log the frame IDs each tool call returns and compute Event R@k against the gold supporting frames (WorldLines). *Shows:* whether a failure was "ungathered" (MemDerive) or "gathered but misused", which is exactly the "finds Mon/Wed/Fri when asked but predicts from recency" pattern.

Suggested order: R4 → R1 → R2 → R7 (folded in) → R3 → R5 → R6.

---

## 5. Closest prior work and how to be distinct

**Closest:**
1. **SimLife** (same question family, same recency/frequency finding, but rendered video).
2. **HUMEMBR** (same system shape: real robot, real office, 20 days, VLM captions + tools; but uncontrolled routines without latent GT).
3. **Perpetua* / PredictiveGraphs** (predict routine object presence from a real lab observed over 3 weeks; no LLM agent or QA).
4. **ReMEmbR** (system template and NaVQA question types).
5. **WorldLines** (programmatic GT, hidden-until-observed, judge validation; text-only).

Runners-up: GEMS (real revisits, change QA, blind floor) and MemDerive (exact-gold derived-state methodology).

**A distinguishing research question:**
> *When a robot's memory is real, noisy, partially observed VLM text, and a latent object routine is known exactly because it was injected, do tool-using LLM agents infer and apply the routine for prediction and anomaly judgments, or do they fall back to recency? And how much of the gap is perception (description recall), retrieval (evidence gathered), and inference (rule applied)?*

SimLife cannot answer the perception part (rendered video, oracle logs). HUMEMBR and EgoLife cannot answer the inference part, because their routines have no known GT. Perpetua answers prediction, but not for language agents. Generative insertion into real patrol footage is what makes the three-way decomposition possible. That decomposition (R1 + R4 + R7) plus a shift dissociation (R5) is the result to aim for.

Secondary contribution: a validated protocol for **memory-supported gold under generative insertion**: landmark-relative edits, verifier-gated retry/drop, visibility-gated gold, and a measured artifact-detectability rate.
