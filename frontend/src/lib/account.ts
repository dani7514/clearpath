"use client";

import { useEffect, useSyncExternalStore } from "react";

import { getMe, signOutSession, type AuthResult, type User } from "@/lib/api";
import { getToken, onTokenChange, setToken } from "@/lib/session";

/** Who is signed in on this device. "loading" until the API has answered once. */
export type AccountState = { status: "loading" } | { status: "signed-out" } | { status: "signed-in"; user: User };

let state: AccountState = { status: "loading" };
const listeners = new Set<() => void>();
let loadedFor: string | null | undefined; // the token the state belongs to

function set(next: AccountState) {
  state = next;
  listeners.forEach((listener) => listener());
}

/** Ask the API who the token belongs to (once per token, or again when forced). */
export async function refreshAccount(force = false): Promise<void> {
  const token = getToken();
  if (!force && token === loadedFor) return;
  loadedFor = token;
  if (!token) return set({ status: "signed-out" });
  try {
    set({ status: "signed-in", user: await getMe() });
  } catch (err) {
    // an expired or revoked session: sign out here too. A network error keeps the device signed in.
    if (err instanceof Error && /sign in/i.test(err.message)) {
      setToken(null);
      loadedFor = null;
      set({ status: "signed-out" });
    } else if (state.status === "loading") {
      set({ status: "signed-out" });
    }
  }
}

export function startSession(result: AuthResult): void {
  setToken(result.token);
  loadedFor = result.token;
  set({ status: "signed-in", user: result.user });
}

export async function signOut(): Promise<void> {
  await signOutSession().catch(() => undefined);
  setToken(null);
  loadedFor = null;
  set({ status: "signed-out" });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const stop = onTokenChange(() => void refreshAccount());
  return () => {
    listeners.delete(listener);
    stop();
  };
}

const LOADING: AccountState = { status: "loading" };

export function useAccount(): AccountState {
  const current = useSyncExternalStore(subscribe, () => state, () => LOADING);
  useEffect(() => {
    void refreshAccount();
  }, []);
  return current;
}

/** Show a fresher copy of the signed-in user (e.g. after a payment). */
export function updateUser(user: User): void {
  if (state.status === "signed-in") set({ status: "signed-in", user });
}
