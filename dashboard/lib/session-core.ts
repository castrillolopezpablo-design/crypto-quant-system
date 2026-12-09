// Lógica pura de sesión (sin dependencias de Next) para poder probarla con node --test.
import { createHash, createHmac, timingSafeEqual } from "node:crypto";

export const SESSION_TTL_SECONDS = 12 * 3600;

function safeEqual(a: string, b: string): boolean {
  const ba = Buffer.from(a);
  const bb = Buffer.from(b);
  return ba.length === bb.length && timingSafeEqual(ba, bb);
}

export function sha256Hex(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

export function checkPassword(password: string, expectedSha256: string | undefined): boolean {
  if (!expectedSha256 || expectedSha256.length !== 64) return false; // sin configurar: denegar
  return safeEqual(sha256Hex(password), expectedSha256.toLowerCase());
}

function sign(payload: string, secret: string): string {
  return createHmac("sha256", secret).update(payload).digest("base64url");
}

export function makeToken(secret: string, nowSec: number = Math.floor(Date.now() / 1000)): string {
  if (secret.length < 32) throw new Error("SESSION_SECRET demasiado corto");
  const exp = String(nowSec + SESSION_TTL_SECONDS);
  return `${exp}.${sign(exp, secret)}`;
}

export function verifyToken(
  token: string | undefined,
  secret: string | undefined,
  nowSec: number = Math.floor(Date.now() / 1000),
): boolean {
  if (!token || !secret || secret.length < 32) return false;
  const [exp, mac] = token.split(".");
  if (!exp || !mac || !/^\d+$/.test(exp)) return false;
  if (Number(exp) <= nowSec) return false;
  return safeEqual(mac, sign(exp, secret));
}
