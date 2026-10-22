import { useRef, useState, type KeyboardEvent } from "react";

import type { GridCategory, GridEntity } from "../../api/arena";
import { cellKey, nextValue, type GridShape, type Mark, type MarkValue, type Marks } from "./gridModel";

interface Props {
  shape: GridShape;
  marks: Marks;
  readOnly: boolean;
  highlight: string | null; // cell key to emphasise (e.g. the latest hint)
  onSet: (entity: string, row: string, value: MarkValue | null) => void;
}

function describe(mark: Mark | undefined): string {
  if (!mark) return "unknown";
  const what = mark.value === "yes" ? "together" : "ruled out";
  return mark.source === "hint" ? `${what} (proven by a hint)` : what;
}

function CellSymbol({ mark }: { mark: Mark | undefined }) {
  if (!mark) return null;
  if (mark.value === "yes") {
    return (
      <span
        aria-hidden="true"
        className={`block h-3.5 w-3.5 rounded-full ${mark.source === "hint" ? "bg-verdigris" : "bg-brass"}`}
      />
    );
  }
  return (
    <span aria-hidden="true" className={`text-lg leading-none ${mark.source === "hint" ? "text-verdigris" : "text-paper-muted"}`}>
      ✕
    </span>
  );
}

function Block({
  anchor,
  category,
  marks,
  readOnly,
  highlight,
  onSet,
}: { anchor: GridCategory; category: GridCategory } & Omit<Props, "shape">) {
  const [active, setActive] = useState<[number, number]>([0, 0]);
  const tableRef = useRef<HTMLTableElement>(null);

  const focusCell = (r: number, c: number) => {
    setActive([r, c]);
    tableRef.current?.querySelector<HTMLButtonElement>(`[data-cell="${r}-${c}"]`)?.focus();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, r: number, c: number, row: GridEntity, entity: GridEntity) => {
    const rows = anchor.entities.length;
    const cols = category.entities.length;
    const moves: Record<string, [number, number]> = {
      ArrowUp: [Math.max(0, r - 1), c],
      ArrowDown: [Math.min(rows - 1, r + 1), c],
      ArrowLeft: [r, Math.max(0, c - 1)],
      ArrowRight: [r, Math.min(cols - 1, c + 1)],
      Home: [r, 0],
      End: [r, cols - 1],
    };
    const move = moves[event.key];
    if (move) {
      event.preventDefault();
      focusCell(move[0], move[1]);
      return;
    }
    if (readOnly) return;
    const key = event.key.toLowerCase();
    const value: MarkValue | null | undefined =
      key === "y" || key === "o" ? "yes" : key === "x" || key === "n" ? "no" : key === "backspace" || key === "delete" ? null : undefined;
    if (value !== undefined) {
      event.preventDefault();
      onSet(entity.id, row.id, value);
    }
  };

  return (
    <div className="max-w-full overflow-x-auto rounded-sm border border-paper/15 bg-ink-raised/60">
      <table ref={tableRef} className="border-collapse">
        <caption className="px-3 pt-3 text-left font-mono text-[0.7rem] uppercase tracking-[0.18em] text-brass">
          {anchor.name} × {category.name}
          {category.ordered && <span className="ml-2 normal-case tracking-normal text-paper-muted">(in order, first to last)</span>}
        </caption>
        <thead>
          <tr>
            <td className="sticky left-0 bg-ink-raised" />
            {category.entities.map((entity) => (
              <th key={entity.id} scope="col" className="min-w-[3.25rem] px-1 pb-2 pt-3 text-center align-bottom text-xs font-medium text-paper">
                {entity.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {anchor.entities.map((row, r) => (
            <tr key={row.id}>
              <th scope="row" className="sticky left-0 bg-ink-raised px-3 py-1 text-left text-sm font-medium text-paper">
                {row.name}
              </th>
              {category.entities.map((entity, c) => {
                const key = cellKey(entity.id, row.id);
                const mark = marks[key];
                const isActive = active[0] === r && active[1] === c;
                return (
                  <td key={entity.id} className="p-0.5">
                    <button
                      type="button"
                      data-cell={`${r}-${c}`}
                      tabIndex={isActive ? 0 : -1}
                      aria-label={`${row.name} and ${entity.name}: ${describe(mark)}`}
                      aria-disabled={readOnly || undefined}
                      onFocus={() => setActive([r, c])}
                      onClick={() => !readOnly && onSet(entity.id, row.id, nextValue(mark?.value))}
                      onKeyDown={(event) => onKeyDown(event, r, c, row, entity)}
                      className={`flex h-11 w-full min-w-[3.25rem] items-center justify-center rounded-sm border transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-brass ${
                        highlight === key
                          ? "border-verdigris bg-verdigris/10"
                          : mark?.source === "hint"
                            ? "border-verdigris/40"
                            : "border-paper/10 hover:border-brass/50"
                      } ${readOnly ? "cursor-default" : ""}`}
                    >
                      <CellSymbol mark={mark} />
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PuzzleGrid({ shape, ...rest }: Props) {
  return (
    <div className="space-y-4">
      {shape.others.map((category) => (
        <Block key={category.id} anchor={shape.anchor} category={category} {...rest} />
      ))}
      <p className="text-xs leading-relaxed text-paper-muted">
        Click a cell to cycle: unknown → <span aria-hidden="true">✕</span> ruled out → <span aria-hidden="true">●</span> together.
        Keyboard: arrows move, <kbd className="font-mono">X</kbd> rules out, <kbd className="font-mono">Y</kbd> marks together,{" "}
        <kbd className="font-mono">Delete</kbd> clears. <span className="text-brass">Gold</span> marks are your own;{" "}
        <span className="text-verdigris">green</span> marks were proven by a hint.
      </p>
    </div>
  );
}
