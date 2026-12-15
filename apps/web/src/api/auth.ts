import { apiFetch } from "./client";

export interface User {
  id: string;
  email: string;
  role: "admin" | "user";
}

export interface LoginResponse {
  access_token: string;
  user: User;
}

export function login(email: string): Promise<LoginResponse> {
  return apiFetch<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function logout(): Promise<void> {
  try {
    await apiFetch("/auth/logout", { method: "POST" });
  } catch {
    // best effort — ignore any failure (e.g. backend down, network error)
  }
}

export function me(): Promise<User> {
  return apiFetch<User>("/auth/me");
}
