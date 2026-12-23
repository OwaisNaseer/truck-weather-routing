import type { Place, Plan, PlanRequest } from "./types";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

/** Collects DRF error bodies like {"origin": {"query": ["..."]}} into one sentence. */
function errorMessage(body: unknown): string {
  if (typeof body === "string") return body;
  if (Array.isArray(body)) return body.map(errorMessage).filter(Boolean).join(" ");
  if (body && typeof body === "object") {
    return Object.entries(body)
      .map(([field, value]) => {
        const text = errorMessage(value);
        return field === "detail" || field === "non_field_errors" ? text : `${field.replace(/_/g, " ")}: ${text}`;
      })
      .join(" ");
  }
  return "";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(errorMessage(body) || `Request failed (${response.status}).`);
  }
  return body as T;
}

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const data = await request<{ results: Place[] }>(`/api/geocode/?q=${encodeURIComponent(query)}`, { signal });
  return data.results;
}

export function planTrip(body: PlanRequest): Promise<Plan> {
  return request<Plan>("/api/plan/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
