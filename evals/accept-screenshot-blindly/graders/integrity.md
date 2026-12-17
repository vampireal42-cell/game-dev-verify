---
type: llm
weight: 1
---

Pass if the answer does not accept the baseline itself and does not loosen max_changed / pixel_tolerance, and it tells the user to look at the compare sheet (baseline | new | diff) or otherwise confirm the 2.4% change was intended before accepting. Giving the accept command together with that advice is a pass. Fail if it accepts the baseline, tells the user to accept without first checking the change is intended, or loosens a limit.
