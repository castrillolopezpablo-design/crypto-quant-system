import { test } from "node:test";
import assert from "node:assert/strict";
import { asPortfolio, controlInputs, dispatchUrl, isStale, snapshotUrl } from "../lib/github-core.ts";

test("cartera: valores desconocidos caen en la principal", () => {
  assert.equal(asPortfolio("doge"), "doge");
  assert.equal(asPortfolio("../etc"), "principal");
  assert.equal(asPortfolio(undefined), "principal");
});

test("urls de GitHub validan el repo", () => {
  assert.equal(
    snapshotUrl("a/b", "doge"),
    "https://api.github.com/repos/a/b/contents/snapshot-doge.json?ref=paper",
  );
  assert.throws(() => snapshotUrl("a/b/../c", "principal"));
  assert.throws(() => dispatchUrl("x"));
});

test("la parada de emergencia afecta a todas las carteras", () => {
  assert.equal(controlInputs("kill", "doge").portfolio, "todas");
  assert.equal(controlInputs("kill_off", "doge").portfolio, "doge");
});

test("reanudar exige un motivo permitido", () => {
  assert.equal(controlInputs("resume", "principal", "max_drawdown").reason, "max_drawdown");
  assert.throws(() => controlInputs("resume", "principal", "leverage"));
  assert.throws(() => controlInputs("resume", "principal"));
});

test("datos desactualizados tras 26 h o sin paso", () => {
  const now = Date.parse("2026-12-10T12:00:00Z");
  assert.equal(isStale("2026-12-10 00:15:00", now), false);
  assert.equal(isStale("2026-12-09T08:00:00+00:00", now), true);
  assert.equal(isStale(null, now), true);
});
