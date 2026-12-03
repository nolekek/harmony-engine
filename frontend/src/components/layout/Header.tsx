import { FileMusic, Sun, Moon } from "lucide-react";
import { useTheme } from "../../hooks/useTheme";
import { Tabs, type TabItem } from "../ui/Tabs";

interface HeaderProps {
  activeTab: "harmonizer" | "grader";
  onTabChange: (tab: "harmonizer" | "grader") => void;
}

const TAB_ITEMS: TabItem[] = [
  { id: "harmonizer", label: "Гармонизация" },
  { id: "grader", label: "Проверка" },
];

export function Header({ activeTab, onTabChange }: HeaderProps) {
  const { theme, toggleTheme } = useTheme();
  const themeLabel = theme === "dark" ? "Переключить на светлую тему" : "Переключить на тёмную тему";

  return (
    <header className="border-b border-border bg-surface-panel">
      <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3 lg:px-7">
        <div className="flex items-center gap-2.5">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-light text-accent-ink">
            <FileMusic className="h-4 w-4" aria-hidden="true" />
          </div>
          <h1 className="text-base font-semibold tracking-tight">Гармонизатор</h1>
        </div>
        <div className="flex max-w-full items-center gap-2.5">
          <Tabs items={TAB_ITEMS} activeId={activeTab} onChange={(id) => onTabChange(id as "harmonizer" | "grader")}
            ariaLabel="Режим работы" />
          <button type="button" aria-label={themeLabel} title={themeLabel} onClick={toggleTheme}
            className="focus-ring grid h-9 w-9 shrink-0 cursor-pointer place-items-center rounded-lg border border-border text-text-secondary hover:bg-surface-subtle">
            {theme === "dark" ? <Sun className="h-4 w-4" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />}
          </button>
        </div>
      </div>
    </header>
  );
}
