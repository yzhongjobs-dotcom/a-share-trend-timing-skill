# Iteration 06 ACCEL arm: acceleration without meaningful pullback

Frozen before viewing Iteration 06 outcome data. Design was proposed to the root and builder without seeing the deep-pullback design. This is a hypothesis about change in pace within an established trend, not a replacement for the default rule. Unlike round 03 C, the decision does not require a new 30-day high; unlike L, it does not require a recent profitable exit. It needs no trough, no pivot and no separate exit.

At trading session t close (only after sufficient warm-up, t >= 65, with zero-based indexing):

1. The prior close was above its SMA20, its SMA20 was above its SMA60, and its SMA60 exceeded its value five sessions earlier (all comparisons strict). No at-close-t value enters this qualification.
2. Over the ten **prior** closes from t−10 to t−1, calculate the maximum close-to-close decline from an ordered earlier peak to a later trough, zero if there is no decline. It cannot exceed 1.5 times ATR14 measured at t−1. No test on today’s low or on a future pivot.
3. Set I(t) = [(C(t)−C(t−5)) − (C(t)−C(t−20))/4] / ATR14(t−1). Require I(t−1) < 1 ≤ I(t), with each impulse normalized by the ATR available at the end of the session *before its own close*. Thus I(t−1) uses ATR(t−2). Also require C(t) > C(t−1). A sustained level above 1 does not keep emitting new signals.
4. Only add an entry when flat, without a pending order and with no V4 action at that date; V4 has priority. Attempt next executable open at identical costs and sizing. Reuse V4 trend exit. No live orders. Do not use opposite arm outcomes to tune this arm, do not combine arms. The only proposed neighborhood is one-at-a-time impulse thresholds 0.75/1.25 if the joint gate freezes them before outcome data. No threshold selected by return.

Reasoning: an already rising market may accelerate without first returning to short-term support. The recent week’s displacement can exceed the pace implied by the recent month by one previous ordinary daily range. This looks for a change of pace, not an all-time or local price maximum. Both pace terms contain the decision close, so a single news gap can trigger a false acceleration; report next-open execution and cost/delay sensitivity rather than filtering hindsight losers. The drawdown exclusion can filter choppy markets but can also miss legitimate accelerated recoveries; that is precisely the separate deep-arm question. Causal rules, exact historical replay and cross-arm review are not evidence of long-term live performance.

Implementation SHA-256: 423a57494779bfe297164b8f4aee09cf4e5732be2401e4fdba3354829db23d2f.
Synthetic tests SHA-256: cd37a0b9ec191619cc9dd32a955acf931acce866d86ed6b155509b85540a6325.
