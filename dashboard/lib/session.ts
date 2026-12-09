import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { makeToken, SESSION_TTL_SECONDS, verifyToken } from "./session-core";

const COOKIE = "cqs_session";

export async function isLoggedIn(): Promise<boolean> {
  const jar = await cookies();
  return verifyToken(jar.get(COOKIE)?.value, process.env.SESSION_SECRET);
}

export async function requireSession(): Promise<void> {
  if (!(await isLoggedIn())) redirect("/login");
}

export async function startSession(): Promise<void> {
  const jar = await cookies();
  jar.set(COOKIE, makeToken(process.env.SESSION_SECRET ?? ""), {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    path: "/",
    maxAge: SESSION_TTL_SECONDS,
  });
}

export async function endSession(): Promise<void> {
  (await cookies()).delete(COOKIE);
}
