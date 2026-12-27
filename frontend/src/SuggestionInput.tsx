import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import {
  scheduleSuggestions, type SuggestionField, type SuggestionResponse,
} from "./mandiSuggestions";

interface Props {
  field: SuggestionField;
  label: string;
  placeholder: string;
  value: string;
  state?: string;
  district?: string;
  onChange: (value: string) => void;
  labels: Record<"recognized" | "suggested" | "notFound" | "unavailable" | "showOptions", string>;
  className?: string;
}

export function SuggestionInput({
  field, label, placeholder, value, state, district, onChange, labels, className = "",
}: Props) {
  const id = useId();
  const wrapperRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [result, setResult] = useState<{ key: string; data: SuggestionResponse | null } | null>(null);
  const [open, setOpen] = useState(false);
  const [browsing, setBrowsing] = useState(false);
  const [active, setActive] = useState(-1);
  const query = browsing ? "" : value;
  const key = JSON.stringify([field, query, state, district]);

  useEffect(() => {
    if (!query.trim() && !browsing) return;
    return scheduleSuggestions(
      { field, query, state, district },
      (data) => setResult({ key, data }),
      () => setResult({ key, data: null }),
    );
  }, [field, query, state, district, key, browsing]);

  useEffect(() => {
    if (!open) return;
    function closeOutside(event: PointerEvent) {
      if (!wrapperRef.current?.contains(event.target as Node)) {
        setOpen(false);
        setBrowsing(false);
        setActive(-1);
      }
    }
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [open]);

  const current = result?.key === key ? result : null;
  const suggestions = current?.data?.suggestions ?? [];
  const expanded = open && suggestions.length > 0;
  const feedback = browsing || !value.trim() || !current ? "" : !current.data ? labels.unavailable
    : current.data.status === "exact_match" ? labels.recognized
    : current.data.status === "suggestions_available" ? labels.suggested : labels.notFound;

  function select(value: string) {
    inputRef.current?.focus();
    onChange(value);
    setOpen(false);
    setBrowsing(false);
    setActive(-1);
  }

  function handleKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      setOpen(false);
      setBrowsing(false);
      setActive(-1);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      if (!value.trim()) setBrowsing(true);
      if (!suggestions.length) return;
      setActive((index) => event.key === "ArrowDown"
        ? (index + 1) % suggestions.length
        : index <= 0 ? suggestions.length - 1 : index - 1);
    } else if (expanded && event.key === "Enter" && active >= 0 && active < suggestions.length) {
      event.preventDefault();
      select(suggestions[active]);
    }
  }

  return (
    <div className={`field suggestion-field ${className}`}>
      <label htmlFor={id}>{label}</label>
      <div
        className="suggestion-input-wrap" ref={wrapperRef}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setOpen(false);
            setBrowsing(false);
            setActive(-1);
          }
        }}
      >
        <input
          ref={inputRef} id={id} value={value} placeholder={placeholder} autoComplete="off"
          role="combobox" aria-autocomplete="list" aria-expanded={expanded}
          aria-controls={expanded ? `${id}-list` : undefined}
          aria-activedescendant={expanded && active >= 0 && active < suggestions.length ? `${id}-option-${active}` : undefined}
          aria-describedby={feedback ? `${id}-feedback` : undefined}
          onChange={(event) => { onChange(event.target.value); setBrowsing(false); setOpen(true); setActive(-1); }}
          onFocus={() => setOpen(true)}
          onKeyDown={handleKey}
        />
        <button
          type="button" className="suggestion-toggle" aria-label={`${labels.showOptions}: ${label}`}
          aria-expanded={expanded} aria-controls={expanded ? `${id}-list` : undefined}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => {
            const show = !(open && browsing);
            inputRef.current?.focus();
            setOpen(show);
            setBrowsing(show);
            setActive(-1);
          }}
        ><span aria-hidden="true">▾</span></button>
        {expanded && (
          <ul id={`${id}-list`} className="suggestion-list" role="listbox" aria-label={label}>
            {suggestions.map((suggestion, index) => (
              <li
                key={suggestion} id={`${id}-option-${index}`} role="option"
                aria-selected={active === index} className={active === index ? "selected" : ""}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => select(suggestion)}
              >{suggestion}</li>
            ))}
          </ul>
        )}
      </div>
      {feedback && <span id={`${id}-feedback`} className="suggestion-feedback" aria-live="polite">{feedback}</span>}
    </div>
  );
}
