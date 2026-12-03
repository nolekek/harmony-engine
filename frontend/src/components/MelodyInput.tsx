import { useState, useRef, useEffect } from "react";
import { ChevronDown } from "lucide-react";
import { Card } from "./ui/Card";
import { PianoKeyboard } from "./melody/PianoKeyboard";
import { MidiInputBar } from "./melody/MidiInputBar";
import { NoteList } from "./melody/NoteList";
import { MelodyFileUpload } from "./melody/MelodyFileUpload";
import { DurationPicker } from "./melody/DurationPicker";
import { recalculateDownbeats, midiToNoteName } from "../utils/durationUtils";
import type { MelodyNote } from "../utils/durationUtils";

export type { MelodyNote };

interface MelodyInputProps {
  melody: MelodyNote[];
  onChange: (newMelody: MelodyNote[]) => void;
  onImport: (melody: MelodyNote[], timeSignature?: string, key?: { tonic: string; mode: string }) => void;
  timeSignature: string;
}

const DEFAULT_SAMPLE_MELODY: MelodyNote[] = [
  { pitch: 64, name: "E4", duration: "half", is_downbeat: true },
  { pitch: 65, name: "F4", duration: "half", is_downbeat: false },
  { pitch: 67, name: "G4", duration: "half", is_downbeat: true },
  { pitch: 64, name: "E4", duration: "half", is_downbeat: false },
  { pitch: 62, name: "D4", duration: "half", is_downbeat: true },
  { pitch: 60, name: "C4", duration: "whole", is_downbeat: false },
];

export function MelodyInput({ melody, onChange, onImport, timeSignature }: MelodyInputProps) {
  const [activeDuration, setActiveDuration] = useState("quarter");
  const [recentPitch, setRecentPitch] = useState<number | null>(null);
  const flashTimer = useRef<number | null>(null);

  useEffect(() => () => {
    if (flashTimer.current !== null) window.clearTimeout(flashTimer.current);
  }, []);

  const handleAddNote = (pitch: number, name?: string) => {
    setRecentPitch(pitch);
    if (flashTimer.current !== null) window.clearTimeout(flashTimer.current);
    flashTimer.current = window.setTimeout(() => setRecentPitch(null), 250);
    const note: MelodyNote = {
      pitch,
      name: name || midiToNoteName(pitch),
      duration: activeDuration,
      is_downbeat: false,
    };
    // Don't overwrite already chosen accents or MusicXML barlines when appending.
    const next = recalculateDownbeats([...melody, note], timeSignature);
    onChange([...melody, next[next.length - 1]]);
  };

  return (
    <Card title="Мелодия" subtitle="Выбери длительность и нажми клавишу">
      <div className="space-y-4">
        <DurationPicker value={activeDuration} onChange={setActiveDuration} />
        <PianoKeyboard onNoteTrigger={handleAddNote} activePitch={recentPitch} />
        <MelodyFileUpload onMelodyLoaded={onImport} timeSignature={timeSignature} />
        <details className="group border-t border-border pt-2">
          <summary className="focus-ring flex cursor-pointer list-none items-center justify-between gap-3 rounded py-1 text-sm font-medium [&::-webkit-details-marker]:hidden">
            <span>Список нот <span className="ml-1 text-text-muted tabular-nums">· {melody.length}</span></span>
            <ChevronDown className="h-4 w-4 shrink-0 text-text-muted group-open:rotate-180" aria-hidden="true" />
          </summary>
          <div className="pt-2">
            <NoteList melody={melody} onChange={onChange} timeSignature={timeSignature}
              onClear={() => onChange([])}
              onSelectSample={() => onChange(recalculateDownbeats(DEFAULT_SAMPLE_MELODY, timeSignature))} />
          </div>
        </details>
        <details className="group border-t border-border pt-2">
          <summary className="focus-ring flex cursor-pointer list-none items-center justify-between gap-3 rounded py-1 text-sm font-medium [&::-webkit-details-marker]:hidden">
            MIDI-клавиатура
            <ChevronDown className="h-4 w-4 shrink-0 text-text-muted group-open:rotate-180" aria-hidden="true" />
          </summary>
          <div className="pt-2"><MidiInputBar onNoteReceived={(pitch) => handleAddNote(pitch)} timeSignature={timeSignature} /></div>
        </details>
      </div>
    </Card>
  );
}
