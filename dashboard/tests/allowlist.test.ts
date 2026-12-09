import { test } from "node:test";
import assert from "node:assert/strict";
import { isAllowed, parseAllowlist } from "../lib/allowlist.ts";

test("correo en la lista entra, sin distinguir mayúsculas ni espacios", () => {
  assert.equal(isAllowed("Pablo@Example.com", " pablo@example.com , otro@x.es"), true);
});

test("correo fuera de la lista no entra", () => {
  assert.equal(isAllowed("intruso@x.es", "pablo@example.com"), false);
});

test("sin lista o sin correo, nadie entra", () => {
  assert.equal(isAllowed("pablo@example.com", undefined), false);
  assert.equal(isAllowed("pablo@example.com", ""), false);
  assert.equal(isAllowed(null, "pablo@example.com"), false);
  assert.equal(parseAllowlist(" , ,").size, 0);
});
