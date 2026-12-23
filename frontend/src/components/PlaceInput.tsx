import { useEffect, useId, useRef, useState } from "react";
import { searchPlaces } from "../api";
import type { Place, PlaceInput as PlaceValue } from "../types";

interface Props {
  label: string;
  placeholder: string;
  value: PlaceValue;
  onChange: (value: PlaceValue) => void;
}

const DEBOUNCE_MS = 300;
const MIN_QUERY_LENGTH = 3;

/** Text input with place suggestions. Picking one stores its coordinates. */
export default function PlaceInput({ label, placeholder, value, onChange }: Props) {
  const id = useId();
  const [suggestions, setSuggestions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  // Only search while the user is typing, not after a suggestion was picked.
  const typing = useRef(false);

  useEffect(() => {
    const query = value.query.trim();
    if (!typing.current || query.length < MIN_QUERY_LENGTH) {
      setSuggestions([]);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      searchPlaces(query, controller.signal)
        .then((places) => {
          setSuggestions(places);
          setActive(0);
          setOpen(true);
        })
        .catch(() => undefined); // suggestions are optional; the server geocodes on submit
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value.query]);

  const pick = (place: Place) => {
    typing.current = false;
    onChange({ query: place.label, lat: place.lat, lon: place.lon });
    setOpen(false);
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || suggestions.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => (i + 1) % suggestions.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => (i - 1 + suggestions.length) % suggestions.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      pick(suggestions[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

  const showList = open && suggestions.length > 0;

  return (
    <div className="field place-input">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        required
        autoComplete="off"
        placeholder={placeholder}
        value={value.query}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        onChange={(event) => {
          typing.current = true;
          onChange({ query: event.target.value, lat: null, lon: null });
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul id={`${id}-list`} className="suggestions" role="listbox">
          {suggestions.map((place, index) => (
            <li
              key={`${place.lat},${place.lon}`}
              role="option"
              aria-selected={index === active}
              className={index === active ? "active" : undefined}
              // mousedown fires before the input's blur, so the click is not lost
              onMouseDown={(event) => {
                event.preventDefault();
                pick(place);
              }}
              onMouseEnter={() => setActive(index)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
