/** Shared validation helpers for numeric form inputs. */

/** Return the raw value when it is empty or a non-negative number; otherwise reject it. */
export function nonNegativeInputValue(raw: string): string | null {
  if (raw === "") return "";
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed >= 0 ? raw : null;
}

/** Return true when a non-empty numeric value is strictly greater than zero. */
export function isPositiveNumberValue(raw: string): boolean {
  if (raw.trim() === "") return false;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed > 0;
}

/** Keyboard keys that would start a negative number. */
export function isNegativeNumberKey(key: string): boolean {
  return key === "-" || key === "Minus" || key === "Subtract";
}

/** Prevent typing a minus sign in a numeric input. */
export function blockNegativeKey(event: { key: string; preventDefault: () => void }): void {
  if (isNegativeNumberKey(event.key)) event.preventDefault();
}

/** Commit a numeric input change only when the value is non-negative. */
export function commitNonNegativeInput(
  event: { target: { value: string } },
  commit: (value: string) => void,
): void {
  const value = nonNegativeInputValue(event.target.value);
  if (value !== null) commit(value);
}
