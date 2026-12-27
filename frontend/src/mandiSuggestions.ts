export type SuggestionField = "state" | "district" | "commodity";
export type SuggestionStatus = "exact_match" | "suggestions_available" | "not_found";

export interface SuggestionQuery {
  field: SuggestionField;
  query: string;
  state?: string;
  district?: string;
}

export interface SuggestionResponse {
  field: SuggestionField;
  query: string;
  exact_match: boolean;
  status: SuggestionStatus;
  suggestions: string[];
}

export function suggestionParams(input: SuggestionQuery): URLSearchParams {
  const params = new URLSearchParams({ field: input.field, q: input.query, limit: "0" });
  if (input.field !== "state" && input.state?.trim()) params.set("state", input.state.trim());
  if (input.field === "commodity" && input.district?.trim()) params.set("district", input.district.trim());
  return params;
}

export async function fetchSuggestions(
  input: SuggestionQuery,
  signal: AbortSignal,
  request: typeof fetch = fetch,
): Promise<SuggestionResponse> {
  const response = await request(`/api/v1/mandi-suggestions?${suggestionParams(input)}`, { signal });
  if (!response.ok) throw new Error("Suggestions unavailable");
  return (await response.json()) as SuggestionResponse;
}

export function scheduleSuggestions(
  input: SuggestionQuery,
  onResult: (result: SuggestionResponse) => void,
  onError: () => void,
  delay = 275,
): () => void {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    void fetchSuggestions(input, controller.signal).then(
      (result) => { if (!controller.signal.aborted) onResult(result); },
      () => { if (!controller.signal.aborted) onError(); },
    );
  }, delay);
  return () => {
    clearTimeout(timer);
    controller.abort();
  };
}
