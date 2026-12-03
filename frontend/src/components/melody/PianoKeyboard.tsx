import { useLayoutEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { audioEngine } from "../../audio/synth";
import { midiToNoteName } from "../../utils/durationUtils";

interface PianoKeyboardProps {
  onNoteTrigger: (pitch: number, name: string) => void;
  activePitch?: number | null;
}

const WHITE = [0, 2, 4, 5, 7, 9, 11, 12];
const BLACK = [[1, 1], [3, 2], [6, 4], [8, 5], [10, 6]];

export function PianoKeyboard({ onNoteTrigger, activePitch }: PianoKeyboardProps) {
  const [octave, setOctave] = useState(4);
  const [focusedPitch, setFocusedPitch] = useState(60);
  const base = (octave + 1) * 12;
  const board = useRef<HTMLDivElement>(null);
  const pendingFocus = useRef<number | null>(null);

  useLayoutEffect(() => {
    if (pendingFocus.current !== null) {
      board.current?.querySelector<HTMLButtonElement>(`[data-pitch="${pendingFocus.current}"]`)?.focus();
      pendingFocus.current = null;
    }
  }, [octave, focusedPitch]);

  function changeOctave(delta: number) {
    const next = octave + delta;
    if (next < 3 || next > 5) return;
    setOctave(next);
    setFocusedPitch((next + 1) * 12);
  }

  function focusPitch(pitch: number) {
    const next = Math.max(48, Math.min(84, pitch));
    if (next === focusedPitch) return;
    pendingFocus.current = next;
    if (next < base || next > base + 12) setOctave(Math.min(5, Math.floor(next / 12) - 1));
    setFocusedPitch(next);
  }

  function handleKeys(event: KeyboardEvent<HTMLDivElement>) {
    const dir = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
    if (!dir && event.key !== "Home" && event.key !== "End") return;
    event.preventDefault();
    focusPitch(dir ? focusedPitch + dir : event.key === "Home" ? 48 : 84);
  }

  function keyProps(pitch: number) {
    const name = midiToNoteName(pitch);
    return {
      "data-pitch": pitch,
      "aria-label": `Клавиша ${name}`,
      tabIndex: pitch === focusedPitch ? 0 : -1,
      onFocus: () => setFocusedPitch(pitch),
      onClick: () => {
        audioEngine.playNote(0, pitch, 0.4);
        onNoteTrigger(pitch, name);
      },
    };
  }

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">Пианино</span>
        <div className="flex items-center gap-1 text-xs text-text-secondary">
          <button type="button" aria-label="Октава ниже" disabled={octave === 3} onClick={() => changeOctave(-1)}
            className="focus-ring grid h-8 w-8 cursor-pointer place-items-center rounded-lg hover:bg-surface-elevated disabled:cursor-default disabled:opacity-35">
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          </button>
          <span className="min-w-12 text-center font-mono" aria-live="polite">C{octave}–C{octave + 1}</span>
          <button type="button" aria-label="Октава выше" disabled={octave === 5} onClick={() => changeOctave(1)}
            className="focus-ring grid h-8 w-8 cursor-pointer place-items-center rounded-lg hover:bg-surface-elevated disabled:cursor-default disabled:opacity-35">
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>
      <div ref={board} onKeyDown={handleKeys} role="group" aria-label="Клавиши: стрелки выбирают ноту, Enter добавляет"
        className="relative flex select-none gap-px rounded-b-lg bg-zinc-400">
        {WHITE.map((offset) => {
          const pitch = base + offset;
          return (
            <button key={pitch} type="button" {...keyProps(pitch)}
              className={`focus-ring flex h-[74px] min-w-0 flex-1 cursor-pointer items-end justify-center rounded-b-md pb-1.5 font-mono text-[10px] leading-none text-zinc-700 ${activePitch === pitch
                ? "bg-indigo-200" : "bg-[#fbfaf7] hover:bg-indigo-50"}`}>
              {offset === 0 || offset === 12 ? midiToNoteName(pitch) : ""}
            </button>
          );
        })}
        {BLACK.map(([offset, position]) => {
          const pitch = base + offset;
          return (
            <button key={pitch} type="button" {...keyProps(pitch)} style={{ left: `${position * 12.5}%` }}
              className={`focus-ring absolute top-0 z-10 h-11 w-[8%] -translate-x-1/2 cursor-pointer rounded-b-md border border-zinc-900 ${activePitch === pitch
                ? "bg-brand" : "bg-zinc-800 hover:bg-zinc-700"}`} />
          );
        })}
      </div>
    </div>
  );
}
