import { DURATIONS, type DurationOption } from "../../utils/durationUtils";

function NoteGlyph({ duration }: { duration: DurationOption }) {
  const hollow = duration.beats >= 2;
  const whole = duration.id === "whole";
  return (
    <svg viewBox="0 0 30 32" width="27" height="28" aria-hidden="true" fill="none">
      <ellipse cx={whole ? 13 : 11} cy={23} rx={whole ? 7 : 5.2} ry="3.8"
        transform={whole ? undefined : "rotate(-21 11 23)"}
        fill={hollow ? "none" : "currentColor"} stroke="currentColor" strokeWidth="1.7" />
      {!whole && <path d="M16 22V5" stroke="currentColor" strokeWidth="1.7" />}
      {duration.beats < 1 && <path d="M16 5c0 4 8 5 7 11" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />}
      {duration.id === "sixteenth" && <path d="M16 11c0 4 8 5 7 11" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />}
      {duration.id.startsWith("dotted_") && <circle cx="22" cy="23" r="1.55" fill="currentColor" />}
    </svg>
  );
}

const MUSICAL_ORDER = [
  "whole", "half", "quarter", "eighth", "dotted_half",
  "dotted_quarter", "dotted_eighth", "sixteenth",
];

export function DurationPicker({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const active = DURATIONS.find((duration) => duration.id === value);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-2">
        <h3 className="text-sm font-semibold">Длительность новой ноты</h3>
        {active && <span className="text-xs text-accent-ink" aria-live="polite">{active.hint}</span>}
      </div>
      <div className="grid grid-cols-4 gap-1.5" role="group" aria-label="Длительность добавляемых нот">
        {MUSICAL_ORDER.map((id) => {
          const duration = DURATIONS.find((item) => item.id === id)!;
          return (
            <button key={id} type="button" aria-label={duration.hint} aria-pressed={value === id}
              title={duration.hint} onClick={() => onChange(id)}
              className={`focus-ring flex min-w-0 cursor-pointer flex-col items-center justify-center gap-0.5 rounded-lg border px-1 py-1.5 text-center text-[11px] leading-tight transition-colors ${value === id
                ? "border-brand bg-brand-light font-semibold text-accent-ink"
                : "border-border bg-surface-panel text-text-secondary hover:border-border-strong hover:text-text-primary"}`}>
              <NoteGlyph duration={duration} />
              <span>{duration.shortName}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
