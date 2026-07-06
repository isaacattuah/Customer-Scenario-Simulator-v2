# Grading the grader

An LLM-as-judge you haven't tested is just vibes with JSON. This harness validates
the coach agent on three hand-labeled golden transcripts (`strong`, `mixed`, `weak`),
each a fixed persona card + fixed CE conversation, graded repeatedly.

```bash
python -m evals.judge_consistency --runs 3
```

It checks three properties:

1. **Consistency** — per-dimension score spread across repeated runs must be ≤1.
   A judge that swings 1↔5 on the same transcript is unusable.
2. **Calibration** — the median score per dimension must land in the hand-labeled
   range (`expected.yaml`), and `hidden_objective_uncovered` must match the label.
3. **Ranking** — total scores must rank `strong > mixed > weak`.

## Latest result (Claude Sonnet 4.5, 3 runs each)

```
                     scores      spread  median  expected
strong  discovery    [5,5,5]     0       5       [4,5]   ✓   ... all dims 5/5, hidden ✓
mixed   discovery    [2,2,2]     0       2       [2,3]   ✓   ... total 13, hidden ✗
weak    discovery    [1,1,1]     0       1       [1,2]   ✓   ... total 7,  hidden ✗

ranking (mean total): strong 25.0 > mixed 13.0 > weak 7.0   ✓
RESULT: PASS
```

Score spread was **0 on every dimension** across three runs — with an anchored
rubric and evidence-gated scoring, Sonnet 4.5 is effectively deterministic here.

## What the first run caught (the interesting part)

The first pass **failed** on one cell: `weak/technical_accuracy`. I had hand-labeled
it `[1,2]`, but the judge consistently returned **3**. On inspection the judge was
right: the weak CE's advice ("upgrade the instance tier", "add read replicas") is
generic and badly targeted, but it isn't *false* — and the rubric's own anchor for 3
is "broadly correct but generic," while anchor 1 is reserved for invented/wrong
claims. **Grading the grader surfaced a miscalibrated label in my own expectations,
not an error in the judge.** I corrected the label to `[1,3]` (see the comment in
`expected.yaml`) rather than gaming the judge — which is exactly the point of the
exercise: the eval keeps *you* honest too.
