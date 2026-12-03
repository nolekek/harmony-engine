import React from "react";
import {
  Sparkles,
  CheckCircle2,
  Layers,
  Clock,
} from "lucide-react";
import { Button } from "./ui/Button";
import { Select } from "./ui/Select";

export interface CandidateSolution {
  id: string;
  rank: number;
  cost: number;
  chords: string[];
  progression_preview: string;
  description: string;
  voicings: Array<{ soprano: number; alto: number; tenor: number; bass: number }>;
  musicxml: string;
  ascii_score: string;
}

interface ControlPanelProps {
  keys: Array<{ tonic: string; mode: string; fifths: number; title?: string; name?: string }>;
  selectedKey: { tonic: string; mode: string };
  onKeyChange: (key: { tonic: string; mode: string }) => void;
  onAutoDetectKey: () => void;
  timeSignature: string;
  onTimeSignatureChange: (val: string) => void;
  allowExtendedRanges: boolean;
  onToggleExtendedRanges: (val: boolean) => void;
  allowSecondaryDominants: boolean;
  onToggleSecondaryDominants: (val: boolean) => void;
  allowAdjacentUnisons: boolean;
  onToggleAdjacentUnisons: (val: boolean) => void;
  relaxHardGates: boolean;
  onToggleRelaxHardGates: (val: boolean) => void;
  onHarmonize: () => void;
  isHarmonizing: boolean;
  isMelodyEmpty?: boolean;
  latencyMs: number | null;
  candidates: CandidateSolution[];
  selectedCandidateId: string | null;
  onSelectCandidate: (candidate: CandidateSolution) => void;
}

export const ControlPanel: React.FC<ControlPanelProps> = ({
  keys,
  selectedKey,
  onKeyChange,
  onAutoDetectKey,
  timeSignature,
  onTimeSignatureChange,
  allowExtendedRanges,
  onToggleExtendedRanges,
  allowSecondaryDominants,
  onToggleSecondaryDominants,
  allowAdjacentUnisons,
  onToggleAdjacentUnisons,
  relaxHardGates,
  onToggleRelaxHardGates,
  onHarmonize,
  isHarmonizing,
  isMelodyEmpty = false,
  latencyMs,
  candidates,
  selectedCandidateId,
  onSelectCandidate,
}) => {
  return (
    <div className="bg-surface-panel border border-border rounded-xl p-4 space-y-4">
      <div className="flex items-center justify-between border-b border-border-subtle pb-3">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-text-primary">
            Настройки гармонизации
          </h2>
        </div>
        {latencyMs !== null && (
          <div className="flex items-center gap-1.5 text-text-muted text-xs tabular-nums">
            <Clock className="w-3.5 h-3.5" />
            <span>{latencyMs} мс</span>
          </div>
        )}
      </div>

      {/* Row 1: Key selection + Auto detect */}
      <div className="flex items-end gap-2">
        <Select
          label="Тональность"
          value={`${selectedKey.tonic}:${selectedKey.mode}`}
          onChange={(e) => {
            const [tonic, mode] = e.target.value.split(":");
            onKeyChange({ tonic, mode });
          }}
        >
          {keys.map((k) => (
            <option key={`${k.tonic}:${k.mode}`} value={`${k.tonic}:${k.mode}`}>
              {k.name ?? k.title ?? `${k.tonic} ${k.mode === "Major" ? "мажор" : "минор"}`}
            </option>
          ))}
        </Select>
        <Button
          variant="secondary"
          size="md"
          onClick={onAutoDetectKey}
          className="shrink-0"
          title="Автоопределить тональность по первой/последней ноте сопрано"
          icon={<Sparkles className="w-3.5 h-3.5 text-amber-500 dark:text-amber-400" />}
        >
          Авто
        </Button>
      </div>

      {/* Time Signature (Meter) Selector */}
      <div className="space-y-1.5">
        <span className="block text-xs font-medium text-text-secondary">Размер</span>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Размер (метр)">
          {[...new Set(["4/4", "3/4", "2/4", "6/8", "3/8", timeSignature])].map((ts) => (
            <button
              key={ts}
              type="button"
              onClick={() => onTimeSignatureChange(ts)}
              aria-pressed={timeSignature === ts}
              className={`flex-1 py-1.5 text-xs font-medium rounded-lg border transition-all cursor-pointer focus-ring ${
                timeSignature === ts
                  ? "bg-brand border-brand text-white "
                  : "bg-surface-elevated/80 hover:bg-surface-elevated border-border text-text-secondary"
              }`}
            >
              {ts}
            </button>
          ))}
        </div>
      </div>

      <details>
        <summary className="focus-ring w-fit cursor-pointer rounded text-sm font-medium text-text-secondary">Дополнительные правила</summary>
        <div className="grid grid-cols-1 gap-2 pt-2">
        <label className="flex items-start gap-3 p-3 bg-surface-elevated/50 hover:bg-surface-elevated border border-border rounded-lg cursor-pointer transition-colors">
          <input
            type="checkbox"
            className="mt-1 rounded accent-[var(--app-brand-primary)] focus-ring"
            checked={allowExtendedRanges}
            onChange={(e) => onToggleExtendedRanges(e.target.checked)}
          />
          <div>
            <div className="text-xs font-semibold text-text-primary">Расширенный диапазон</div>
            <div className="text-[11px] text-text-muted leading-tight">
              {allowExtendedRanges
                ? "Инструментальный диапазон (C2-C6)"
                : "Строгий классический хор SATB"}
            </div>
          </div>
        </label>

        <label className="flex items-start gap-3 p-3 bg-surface-elevated/50 hover:bg-surface-elevated border border-border rounded-lg cursor-pointer transition-colors">
          <input
            type="checkbox"
            className="mt-1 rounded accent-[var(--app-brand-primary)] focus-ring"
            checked={allowSecondaryDominants}
            onChange={(e) => onToggleSecondaryDominants(e.target.checked)}
          />
          <div>
            <div className="text-xs font-semibold text-text-primary">Побочные доминанты</div>
            <div className="text-[11px] text-text-muted leading-tight">
              Разрешить альтерированные DD, D7/x
            </div>
          </div>
        </label>

        <label
          className="flex items-start gap-3 p-3 bg-surface-elevated/50 hover:bg-surface-elevated border border-border rounded-lg cursor-pointer transition-colors"
          title="Опциональное послабление: разрешить унисоны соседних голосов (S=A, A=T, T=B). По умолчанию строгий классический запрет."
        >
          <input
            type="checkbox"
            className="mt-1 rounded accent-[var(--app-brand-primary)] focus-ring"
            checked={allowAdjacentUnisons}
            onChange={(e) => onToggleAdjacentUnisons(e.target.checked)}
          />
          <div>
            <div className="text-xs font-semibold text-text-primary">Унисоны соседних голосов</div>
            <div className="text-[11px] text-text-muted leading-tight">
              Разрешить S=A, A=T, T=B (по умолчанию запрещено)
            </div>
          </div>
        </label>

        <label
          className="flex items-start gap-3 p-3 bg-surface-elevated/50 hover:bg-surface-elevated border border-border rounded-lg cursor-pointer transition-colors"
          title="Если строгого решения нет, показать вариант с нарушениями."
        >
          <input
            type="checkbox"
            className="mt-1 rounded accent-[var(--app-brand-primary)] focus-ring"
            checked={relaxHardGates}
            onChange={(e) => onToggleRelaxHardGates(e.target.checked)}
          />
          <div>
            <div className="text-xs font-semibold text-text-primary">Показать вариант с нарушениями</div>
            <div className="text-[11px] text-text-muted leading-tight">
              Только если строгого решения нет
            </div>
          </div>
        </label>
      </div>
      </details>

      {/* Harmonize Action Button */}
      <Button
        variant="primary"
        size="lg"
        onClick={onHarmonize}
        disabled={isHarmonizing || isMelodyEmpty}
        className="w-full "
      >
        {isHarmonizing ? "Подбираю гармонию…" : "Гармонизовать мелодию"}
      </Button>

      {/* Candidate Selector (Top-3 pool) */}
      {candidates.length > 0 && (
        <div className="space-y-2 pt-2 border-t border-border-subtle">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-text-secondary">
              <Layers className="w-4 h-4 text-brand" />
              <span>Варианты · {candidates.length}</span>
            </div>

          </div>

          <div className="grid grid-cols-1 gap-2.5">
            {candidates.map((cand) => {
              const isSelected = cand.id === selectedCandidateId;
              const progression = cand.chords.join(" · ");
              return (
                <button
                  key={cand.id}
                  type="button"
                  aria-label={`Выбрать решение #${cand.rank}: ${cand.description}`}
                  aria-pressed={isSelected}
                  onClick={() => onSelectCandidate(cand)}
                  className={`min-w-0 p-2.5 rounded-lg border text-left cursor-pointer transition-colors focus-ring ${
                    isSelected
                      ? "bg-brand-light border-brand"
                      : "bg-surface-panel border-border hover:bg-surface-subtle hover:border-border-strong"
                  }`}
                >
                  <span className="flex items-center justify-between gap-2 text-xs">
                    <span className="flex items-center gap-1.5 font-medium">
                      {isSelected && <CheckCircle2 className="h-3.5 w-3.5 text-brand" />}
                      Вариант {cand.rank}
                    </span>
                    <span className="text-text-muted tabular-nums">Штраф {Math.abs(cand.cost)}</span>
                  </span>
                  <span title={progression} className="mt-1 block truncate text-xs text-text-secondary">
                    {progression}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
