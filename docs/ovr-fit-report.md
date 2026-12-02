# Overall-from-attributes: fit report

Question: can the stored overall (`hFLF`) be reproduced from the player's card attributes with a simple formula of our own?
This report is aggregate numbers only (no names, no per-player ratings). Reproduce it with
`python scripts/fit_ovr.py <test slot folder>` (read-only: it refuses RosterCustom4 and works on a temp copy).

## Method
- Data: test slot RosterCustom5 (RosterCustom6 gives identical NHL numbers). Fit set = players on NHL teams (team number 1-32),
  716 skaters and 79 goalies. The 25 skater / 19 goalie card attributes only; the hidden columns are not used.
- Model: ordinary least squares, overall = intercept + sum(weight x attribute), one model per position (C, LW, RW, LD, RD, G).
  Predictions are rounded to a whole number, as the game shows them.
- "cv" = 5-fold cross-validation (fit on 80%, score the other 20%), to show the fit is not just memorising.
- Our own derived coefficients would be committed; the source ratings never.

## Per-position fit (NHL players, rounded prediction vs stored overall)
| Pos | n | mean abs err | max abs err | within +-1 | within +-2 | cv mean | cv max | cv within +-1 | cv within +-2 |
|---|---|---|---|---|---|---|---|---|---|
| C  | 213 | 0.63 | 2 | 91.1% | 100%  | 0.71 | 3 | 87.8% | 98.1% |
| LW | 148 | 0.66 | 4 | 91.9% | 98.6% | 0.82 | 6 | 83.8% | 96.6% |
| RW | 103 | 0.76 | 3 | 86.4% | 97.1% | 1.21 | 6 | 70.9% | 89.3% |
| LD | 140 | 0.70 | 2 | 87.9% | 100%  | 0.87 | 3 | 78.6% | 96.4% |
| RD | 112 | 0.47 | 2 | 94.6% | 100%  | 0.79 | 5 | 85.7% | 95.5% |
| G  |  79 | 0.41 | 2 | 98.7% | 100%  | 0.71 | 2 | 82.3% | 100%  |

Worst 5 absolute errors in-sample: C 2,2,2,2,2; LW 4,3,2,2,2; RW 3,3,3,2,2; LD, RD 2,2,2,2,2; G 2,1,1,1,1.

Reading: a linear formula tracks the stored overall to about one point on average. It is not exact (the game's real formula is
likely non-linear or has position-specific terms), and RW is the weakest because there are only 103 samples for 26 parameters,
which is why its cross-validated error is higher. The goalie sample (79 for 20 parameters) is also small.

## One pooled skater model vs per-position models
| Model | n | mean abs | max abs | within +-1 | within +-2 |
|---|---|---|---|---|---|
| One pooled skater fit | 716 | 0.85 | 6 | 83.0% | 94.6% |
| Per-position fits | 716 | 0.64 | 4 | 90.5% | 99.3% |

Pooled error by position: C 0.66, LW 0.77, RW 1.00, LD 1.01, RD 0.96 (mean abs). Defence and wingers lose the most, so
**per-position weights are worth it**. Pooled would be acceptable only for a rough warning.

## Non-NHL players scored with the NHL-trained model
Mean abs error 0.7 (G) to 2.7 (RW); 53-88% within +-1; but max errors up to 77. The large misses are players whose stored overall
and attributes disagree in the save itself (for example players created or edited by this tool, or with unset attributes). They are
real cases the new warning should catch; they are not noise from the fit.

## Sanity check for the "all attributes at 1" concern
Extrapolating the linear models to every attribute = 1 gives roughly -9 to -33 (C -11, LW -9, RW -18, LD -23, RD -20, G -33).
So a derived value clamped to the 40-99 range would be 40, and a stored 90 would differ from it by ~50: any sensible warning
threshold catches it. (The linear models are only trustworthy for realistic attribute ranges, roughly the NHL population fitted.)

## Suggested warning threshold
- Soft warning when |stored or typed overall - derived| >= 4 (the in-sample worst case for 5 of 6 positions is <= 3; cross-validated 95th percentile is <= 3).
- Loud warning when the difference is >= 8.
- Expect an occasional false alarm of 3-4 for an RW or LW because the fit is approximate; the message should say the formula is our own approximation.

## Caveats
- Only one roster snapshot, and NHL players only. Small samples for RW and G.
- Linear is an assumption. If you want a tighter fit, the next step is checking whether a non-linear or per-role term helps; I have not tried it.
- Coefficients are properties of the data in the slot. Fitting them is fine to commit as our own numbers, but they would drift if the game ratings were updated.

## Update: the shipped weights are non-negative
The table above is the plain least-squares fit. It uses about 11 negative weights per skater position (compensating for correlated
attributes), so raising an attribute could lower the derived overall. The shipped weights in `tool/ovr_calc.py` are a
non-negative least-squares fit instead (monotonic, easier to explain). Cost: in-sample mean abs error 0.43-1.0 (C 0.85, LW 0.94,
RW 0.98, LD 1.00, RD 0.66, G 0.43) and 91-99% within +-2 in cross-validation. Cross-validated pooled error percentiles:
90% <= 2, 95% <= 3, 98% <= 4, 99% <= 5; 2.5% of players are off by 4+, 1.1% by 5+, 0.25% by 8+.
So the shipped warning thresholds are **soft >= 5, loud >= 10** (not 4/8) to keep false alarms near 1%.
Existing players keep their stored overall; the formula only supplies the size of an edit and the warning.
