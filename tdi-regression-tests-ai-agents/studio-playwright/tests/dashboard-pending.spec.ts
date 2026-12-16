import { test } from '@playwright/test';

// Paused at the user's request on 2026-11-06. The configured Super Admin identity has
// no own experiment runs. Assume Role changes permissions, not the actor email, so it
// cannot prove that a different user's newer run leaves this actor's older run visible.
// Resume only with two approved real Dev test identities and an isolated dataset.
test.fixme('DASH-004 real older-own/newer-other run ordering @real @p0', async () => {
  // Create one scored run as Builder A, a later run on the same dataset as Builder B,
  // then compare Builder A's overview bucket and My runs drilldown with its own run.
});

// Paused at the user's request on 2026-11-06. Existing Dev datasets have 0.79 and
// 0.80 preview scores, but these runs belong to other users; no 0.81 fixture was
// found for this actor. A browser-intercepted overview cannot prove API scoring.
// Resume with exact raw-score fixtures owned by the account used for the dashboard.
test.fixme('DASH-005 real metric boundaries 0.79, 0.80 and 0.81 @real @p1', async () => {
  // Compare completed run outcomes at routing/correctness >= 0.8 and stored
  // faithfulness > 0.8 with the overview's Passed and Failed buckets.
});
