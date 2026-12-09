import { test } from "node:test";
import assert from "node:assert/strict";
import { checkPassword, makeToken, sha256Hex, verifyToken, SESSION_TTL_SECONDS } from "../lib/session-core.ts";

const SECRET = "x".repeat(40);

test("token válido se verifica", () => {
  const now = 1_000_000;
  assert.equal(verifyToken(makeToken(SECRET, now), SECRET, now + 10), true);
});

test("token caducado se rechaza", () => {
  const now = 1_000_000;
  assert.equal(verifyToken(makeToken(SECRET, now), SECRET, now + SESSION_TTL_SECONDS + 1), false);
});

test("token manipulado o con otro secreto se rechaza", () => {
  const t = makeToken(SECRET, 1_000_000);
  const [exp, mac] = t.split(".");
  assert.equal(verifyToken(`${Number(exp) + 9999}.${mac}`, SECRET, 1_000_000), false);
  assert.equal(verifyToken(t, "y".repeat(40), 1_000_000), false);
  assert.equal(verifyToken(undefined, SECRET), false);
  assert.equal(verifyToken("basura", SECRET), false);
});

test("secreto corto o ausente: todo se deniega", () => {
  assert.throws(() => makeToken("corto"));
  assert.equal(verifyToken("1.abc", undefined), false);
});

test("contraseña: hash correcto, incorrecto y sin configurar", () => {
  const h = sha256Hex("hunter2");
  assert.equal(checkPassword("hunter2", h), true);
  assert.equal(checkPassword("otra", h), false);
  assert.equal(checkPassword("hunter2", undefined), false);
  assert.equal(checkPassword("hunter2", ""), false);
});
