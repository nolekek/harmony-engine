import { useState, useRef, useEffect, lazy, Suspense } from "react";
import { AlertCircle } from "lucide-react";
import { Header } from "./components/layout/Header";
import { MelodyInput } from "./components/MelodyInput";
import { ControlPanel } from "./components/ControlPanel";
import { AudioControls } from "./components/AudioControls";
import { GraderPanel } from "./components/GraderPanel";
import type { GraderReportData, GraderMeta } from "./components/GraderPanel";
import { ExportBar } from "./components/ExportBar";
import { useHarmonizer } from "./hooks/useHarmonizer";
import type { TabScoreState } from "./types/harmony";
import { recalculateDownbeats, type MelodyNote } from "./utils/durationUtils";
import type { SATBVoicing } from "./audio/synth";

const ScoreDisplay = lazy(() =>
  import("./components/ScoreDisplay").then((m) => ({ default: m.ScoreDisplay }))
);

const ScoreFallback = (
  <div className="flex h-64 items-center justify-center rounded-xl border border-border bg-surface-elevated p-6 text-text-muted">
    <div className="flex items-center gap-2 text-sm">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand border-t-transparent" />
      <span>Загрузка партитуры (OSMD)...</span>
    </div>
  </div>
);

const INITIAL_MELODY: MelodyNote[] = [
  { pitch: 64, name: "E4", duration: "half", is_downbeat: true },
  { pitch: 65, name: "F4", duration: "half", is_downbeat: false },
  { pitch: 67, name: "G4", duration: "half", is_downbeat: true },
  { pitch: 64, name: "E4", duration: "half", is_downbeat: false },
  { pitch: 62, name: "D4", duration: "half", is_downbeat: true },
  { pitch: 60, name: "C4", duration: "whole", is_downbeat: false },
];

const INITIAL_GRADER_STATE: TabScoreState = {
  musicxml: "",
  voicings: [],
  chords: [],
  asciiScore: "",
  title: "Проверка голосоведения",
  problemMeasures: [],
  durations: [],
  key: { tonic: "C", mode: "Major" },
  timeSignature: "4/4",
  currentPlaybackIndex: -1,
};

export function App() {
  const [activeTab, setActiveTab] = useState<"harmonizer" | "grader">("harmonizer");

  const {
    melody,
    setMelody,
    canonicalKeys,
    selectedKey,
    setSelectedKey,
    timeSignature,
    setTimeSignature,
    allowExtendedRanges,
    setAllowExtendedRanges,
    allowSecondaryDominants,
    setAllowSecondaryDominants,
    allowAdjacentUnisons,
    setAllowAdjacentUnisons,
    relaxHardGates,
    setRelaxHardGates,
    isHarmonizing,
    latencyMs,
    moduleReport,
    candidates,
    selectedCandidate,
    errorMessage,
    setErrorMessage,
    errorDiagnostics,
    setErrorDiagnostics,
    harmonizerScore,
    setHarmonizerScore,
    clearHarmonizationResult,
    handleHarmonize,
    handleAutoDetectKey,
    handleSelectCandidate,
    abortControllerRef,
  } = useHarmonizer(INITIAL_MELODY);

  const [graderScore, setGraderScore] = useState<TabScoreState>(INITIAL_GRADER_STATE);

  const handleMelodyChange = (next: MelodyNote[]) => {
    clearHarmonizationResult();
    setMelody(next);
  };

  const handleMelodyImport = (notes: MelodyNote[], meter?: string, key?: { tonic: string; mode: string }) => {
    const nextMeter = meter || timeSignature;
    if (nextMeter !== timeSignature) setTimeSignature(nextMeter);
    if (key?.tonic && key.mode) setSelectedKey({ tonic: key.tonic, mode: key.mode });
    const computed = recalculateDownbeats(notes, nextMeter);
    handleMelodyChange(computed.map((note, index) => ({
      ...note,
      is_downbeat: typeof notes[index].is_downbeat === "boolean"
        ? notes[index].is_downbeat : note.is_downbeat,
    })));
  };

  const initialHarmonizeRef = useRef(false);
  useEffect(() => {
    if (initialHarmonizeRef.current) return;
    // Run after the development-mode effect setup/cleanup replay.
    const timer = window.setTimeout(() => {
      initialHarmonizeRef.current = true;
      void handleHarmonize();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [handleHarmonize]);

  useEffect(() => () => {
    abortControllerRef.current?.abort();
  }, [abortControllerRef]);

  const handleGradeComplete = (
    report: GraderReportData,
    musicxml: string,
    voicings: SATBVoicing[],
    meta?: GraderMeta
  ) => {
    setGraderScore((prev) => ({
      ...prev,
      musicxml,
      voicings,
      chords: meta?.chords ?? prev.chords,
      asciiScore: meta?.asciiScore ?? prev.asciiScore,
      problemMeasures: report.problem_measures,
      title: `Оценка: ${report.grade}`,
      key: meta?.key ?? selectedKey,
      timeSignature: meta?.timeSignature ?? timeSignature,
      durations: meta?.durations ?? voicings.map((v) => v.duration || "half"),
      currentPlaybackIndex: -1,
    }));
  };

  const handleHighlightMeasure = (m: number) => {
    setGraderScore((prev) => ({
      ...prev,
      problemMeasures: [m],
    }));
  };

  return (
    <div className="min-h-screen bg-surface-subtle text-text-primary flex flex-col font-sans transition-colors">
      <Header activeTab={activeTab} onTabChange={setActiveTab} />

      <main className="flex-1 w-full max-w-[1480px] mx-auto px-4 py-5 lg:px-7 lg:py-6 space-y-4">
        {errorMessage && (
          <div
            role="alert"
            className="rounded-xl border border-rose-600/30 bg-rose-500/10 p-4 text-rose-900 dark:text-rose-100"
          >
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-rose-800 dark:text-rose-200">Гармонизация не получилась</h3>
                  <button
                    type="button"
                    onClick={() => {
                      setErrorMessage(null);
                      setErrorDiagnostics([]);
                    }}
                    className="text-xs text-rose-400 hover:text-rose-200 transition-colors focus-ring rounded"
                  >
                    ✕ Закрыть
                  </button>
                </div>
                <p className="mt-1 text-sm break-words">{errorMessage}</p>
                {errorDiagnostics.length > 0 && (
                  <div className="mt-3 border-t border-rose-900/60 pt-2.5">
                    <span className="text-xs font-semibold uppercase tracking-wider text-rose-400">
                      Диагностика голосоведения:
                    </span>
                    <ul className="mt-1.5 space-y-1 list-disc list-inside text-xs text-rose-800 dark:text-rose-200 font-mono">
                      {errorDiagnostics.map((diag, idx) => (
                        <li key={idx}>{diag}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === "harmonizer" ? (
          <div
            id="panel-harmonizer"
            role="tabpanel"
            aria-labelledby="tab-harmonizer"
            className="grid grid-cols-1 gap-5 items-start lg:grid-cols-[minmax(340px,400px)_minmax(0,1fr)]"
          >
            <div className="min-w-0 space-y-4">
              <MelodyInput
                melody={melody}
                onChange={handleMelodyChange}
                onImport={handleMelodyImport}
                timeSignature={timeSignature}
              />
              <ControlPanel
                keys={canonicalKeys}
                selectedKey={selectedKey}
                onKeyChange={setSelectedKey}
                onAutoDetectKey={handleAutoDetectKey}
                timeSignature={timeSignature}
                onTimeSignatureChange={setTimeSignature}
                allowExtendedRanges={allowExtendedRanges}
                onToggleExtendedRanges={setAllowExtendedRanges}
                allowSecondaryDominants={allowSecondaryDominants}
                onToggleSecondaryDominants={setAllowSecondaryDominants}
                allowAdjacentUnisons={allowAdjacentUnisons}
                onToggleAdjacentUnisons={setAllowAdjacentUnisons}
                relaxHardGates={relaxHardGates}
                onToggleRelaxHardGates={setRelaxHardGates}
                onHarmonize={handleHarmonize}
                isHarmonizing={isHarmonizing}
                isMelodyEmpty={melody.length === 0}
                latencyMs={latencyMs}
                candidates={candidates}
                selectedCandidateId={selectedCandidate?.id || null}
                onSelectCandidate={handleSelectCandidate}
              />
            </div>

            <div className="min-w-0 space-y-4">
              <Suspense fallback={ScoreFallback}>
                <ScoreDisplay
                  musicxml={harmonizerScore.musicxml}
                  currentChordIndex={harmonizerScore.currentPlaybackIndex}
                  problemMeasures={harmonizerScore.problemMeasures}
                  title={harmonizerScore.musicxml ? harmonizerScore.title : undefined}
                />
              </Suspense>

              <AudioControls
                voicings={harmonizerScore.voicings}
                durations={harmonizerScore.durations}
                currentChordIndex={harmonizerScore.currentPlaybackIndex}
                onStepChange={(idx) =>
                  setHarmonizerScore((prev) => ({ ...prev, currentPlaybackIndex: idx }))
                }
              />

              <ExportBar
                voicings={harmonizerScore.voicings}
                chords={harmonizerScore.chords}
                keyObj={harmonizerScore.key}
                timeSignature={harmonizerScore.timeSignature}
                asciiScore={harmonizerScore.asciiScore}
                durations={harmonizerScore.durations}
              />
              {moduleReport && <details className="rounded-xl border border-border bg-surface-panel px-4 py-3 text-sm">
                <summary className="focus-ring cursor-pointer rounded font-medium">Анализ и ход поиска</summary>
                <div className="pt-3 space-y-3 text-text-secondary">
                <p>Предполагаемые фразы (номера нот): {moduleReport.analysis?.phrases?.map((p) => `${p.start + 1}–${p.end}${p.reason === "explicit" ? " (задано вами)" : " (предположение)"}`).join("; ") || "не определены"}.</p>
                {moduleReport.analysis?.sections && moduleReport.analysis.sections.length > 0 && <div>
                  <h3 className="font-medium">Крупные разделы мелодии</h3>
                  <ul className="mt-1 space-y-1">
                    {moduleReport.analysis.sections.map((section, i) => {
                      const kinds: Record<string, string> = {
                        period_candidate: "возможный период",
                        closed_section_candidate: "возможный завершённый раздел",
                        open_section: "открытый раздел",
                      };
                      const evidenceNames: Record<string, string> = {
                        related_openings: "похожие начала фраз",
                        dominant_then_tonic_close: "сначала доминантовое, затем тоническое завершение",
                        tonic_close: "тоническое завершение",
                        contrasting_next_opening: "следующая фраза начинается иначе",
                        remaining_material: "оставшийся материал мелодии",
                      };
                      const evidence = section.evidence.map((item) => evidenceNames[item] || item).join("; ");
                      return <li key={`${section.start}-${section.end}-${i}`}>
                        Ноты {section.start + 1}–{section.end}: {kinds[section.kind] || section.kind}{evidence ? ` (${evidence})` : ""}.
                      </li>;
                    })}
                  </ul>
                </div>}
                <p>{moduleReport.search_status === "solved" ? "Решение найдено." : "Поиск завершён без решения в заданных пределах."}</p>
                <details><summary className="cursor-pointer">Как модули передавали задачу</summary>
                  <ol className="mt-2 space-y-1">{moduleReport.module_trace?.map((step, i) => {
                    const names: Record<string, string> = { analysis: "Анализ мелодии", functions: "Функции", notes: "Ноты", coordinator: "Общий процесс" };
                    const reasons: Record<string, string> = { analysis_ready: "Разметка готова", plan_ready: "План функций передан для подбора нот", plan_realized: "План удалось разложить на четыре голоса", plan_search_converged: "Поиск остановлен после стабилизации найденных вариантов", plan_not_realizable: "Для этого плана ноты не сложились — нужен другой план", no_plan: "Не удалось составить план — пересмотр разметки", plans_not_realizable: "Планы не подошли — пересмотр разметки", local_function_repair: "Замена функций в проблемном месте", targeted_function_repair: "Подбор другой функции рядом с проблемной нотой", diagnostic_form_revision: "Проверяем другую границу фраз по найденной ошибке", form_revision_selected: "Новая разметка улучшила результат — оставляем её", form_revision_rejected: "Новая разметка не улучшила результат — оставляем прежнее решение", solved: "Готово", revision_limit: "Достигнут предел пересмотров", budget_exhausted: "Время поиска закончилось", explicit_relaxed_retry: "Повтор с явно разрешёнными послаблениями" };
                    const request = step.request;
                    const ruleNames: Record<string, string> = {
                      NO_CANDIDATES: "для аккорда нет подходящего расположения голосов",
                      SYNTAX_NO_D_TO_S: "доминанта переходит в субдоминанту внутри фразы",
                      PARALLEL_OCTAVES: "параллельные октавы",
                      PARALLEL_FIFTHS: "параллельные квинты",
                      PARALLEL_DIM5_P5: "запрещённый переход из уменьшённой квинты в чистую",
                      VOICE_OVERLAPPING: "голос заходит в область соседнего голоса",
                      MELODIC_AUGMENTED_INTERVAL: "увеличенный интервал в одном из голосов",
                      MELODIC_SEVENTH_LEAP: "скачок на септиму в одном из голосов",
                      MELODIC_TWO_LEAPS_SAME_DIRECTION: "два скачка подряд в одну сторону",
                      RESOLUTION_SEVENTH_DOWN: "септима предыдущего аккорда не разрешилась как требуется",
                      CADENCE_K64_STRONG_BEAT: "K64 стоит недостаточно сильно относительно доминанты",
                    };
                    const explanation = request?.rule_ids?.reduce((text, rule) => text.replaceAll(rule, ruleNames[rule] || "ограничение голосоведения"), request.explanation || "") || request?.explanation;
                    const actionNames: Record<string, string> = {
                      change_functions: "изменить функции",
                      split_phrase: "разделить фразу",
                      merge_phrase: "объединить фразы",
                      input_constraint: "проверить ограничение исходных данных",
                    };
                    return <li key={i}>
                      {names[step.from] || step.from} → {names[step.to] || step.to}: {reasons[step.reason] || step.reason}
                      {request && <div className="ml-4 text-text-muted">
                        {request.step !== undefined && <span>Проблемная нота №{request.step + 1}. </span>}
                        {request.action && <span>Действие: {actionNames[request.action] || request.action}. </span>}
                        {explanation && <span>{explanation} </span>}
                        {request.rule_ids && request.rule_ids.length > 0 && <details className="inline-block">
                          <summary className="cursor-pointer inline">Правила: {request.rule_ids.length}</summary>
                          <span className="ml-1 font-mono">{request.rule_ids.join(", ")}</span>
                        </details>}
                      </div>}
                    </li>;
                  })}</ol>
                </details>
              </div></details>}
            </div>
          </div>
        ) : (
          <div
            id="panel-grader"
            role="tabpanel"
            aria-labelledby="tab-grader"
            className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
          >
            <div className="lg:col-span-6 space-y-6">
              <GraderPanel
                selectedKey={selectedKey}
                timeSignature={timeSignature}
                allowExtendedRanges={allowExtendedRanges}
                onGradeComplete={handleGradeComplete}
                onHighlightMeasure={handleHighlightMeasure}
              />
            </div>

            <div className="lg:col-span-6 space-y-5">
              <Suspense fallback={ScoreFallback}>
                <ScoreDisplay
                  musicxml={graderScore.musicxml}
                  currentChordIndex={graderScore.currentPlaybackIndex}
                  problemMeasures={graderScore.problemMeasures}
                  title={graderScore.musicxml ? graderScore.title : undefined}
                />
              </Suspense>

              <AudioControls
                voicings={graderScore.voicings}
                durations={graderScore.durations}
                currentChordIndex={graderScore.currentPlaybackIndex}
                onStepChange={(idx) =>
                  setGraderScore((prev) => ({ ...prev, currentPlaybackIndex: idx }))
                }
              />

              <ExportBar
                voicings={graderScore.voicings}
                chords={graderScore.chords}
                keyObj={graderScore.key}
                timeSignature={graderScore.timeSignature}
                asciiScore={graderScore.asciiScore}
                durations={graderScore.durations}
              />
            </div>
          </div>
        )}
      </main>

      <footer className="border-t border-border bg-surface py-4 px-6 text-center text-xs text-text-muted">
        Четырёхголосие · SATB
      </footer>
    </div>
  );
}

export default App;
