import type { Difficulty } from "../api/arena";

const ORDER: Difficulty[] = ["easy", "medium", "hard"];

/**
 * Pick up to `count` items to feature: the first of each difficulty (easy,
 * medium, hard) in the order the API returned them, then the rest in that
 * order. Deterministic, so the home page does not shuffle between visits.
 */
export function pickFeatured<T extends { difficulty: string }>(items: readonly T[], count: number): T[] {
  const picked: T[] = [];
  for (const difficulty of ORDER) {
    const first = items.find((i) => i.difficulty === difficulty);
    if (first && picked.length < count) picked.push(first);
  }
  for (const item of items) {
    if (picked.length >= count) break;
    if (!picked.includes(item)) picked.push(item);
  }
  return picked;
}
