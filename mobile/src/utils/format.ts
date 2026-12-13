import type { AvailabilitySummary } from '@/api/types';

/** Ukrainian plural forms: plural(5, ['хвилина', 'хвилини', 'хвилин']) */
export function plural(n: number, forms: [string, string, string]): string {
  const abs = Math.abs(n) % 100;
  const last = abs % 10;
  if (abs > 10 && abs < 20) return forms[2];
  if (last > 1 && last < 5) return forms[1];
  if (last === 1) return forms[0];
  return forms[2];
}

export function formatMinutes(min: number | null | undefined): string {
  if (min == null) return '—';
  if (min < 60) return `${min} хв`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h} год ${m} хв` : `${h} год`;
}

export function formatQuantity(q: number | null | undefined): string {
  if (q == null) return '';
  const rounded = Math.round(q * 100) / 100;
  return String(rounded).replace('.', ',');
}

export const UNIT_LABELS: Record<string, string> = { g: 'г', kg: 'кг', ml: 'мл', l: 'л', pcs: 'шт' };

export function greeting(date = new Date()): string {
  const h = date.getHours();
  if (h < 5) return 'Доброї ночі';
  if (h < 12) return 'Доброго ранку';
  if (h < 18) return 'Доброго дня';
  return 'Доброго вечора';
}

/** "2026-03-08" -> "08.03.2026" */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '';
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

/** "08.03.2026" -> "2026-03-08" or null when invalid */
export function parseUaDate(text: string): string | null {
  const m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(text.trim());
  if (!m) return null;
  const [, d, mo, y] = m;
  const date = new Date(Number(y), Number(mo) - 1, Number(d));
  if (date.getMonth() !== Number(mo) - 1 || date.getDate() !== Number(d)) return null;
  return `${y}-${mo.padStart(2, '0')}-${d.padStart(2, '0')}`;
}

export function isoInDays(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function expiryLabel(days: number | null | undefined): { text: string; tone: 'danger' | 'warning' | 'neutral' } | null {
  if (days == null) return null;
  if (days < 0) return { text: 'Термін минув', tone: 'danger' };
  if (days === 0) return { text: 'Спливає сьогодні', tone: 'danger' };
  if (days <= 3) return { text: `Ще ${days} ${plural(days, ['день', 'дні', 'днів'])}`, tone: 'warning' };
  return { text: `Ще ${days} ${plural(days, ['день', 'дні', 'днів'])}`, tone: 'neutral' };
}

/** Honest availability text: when the pantry is empty we only state how many ingredients are needed. */
export function availabilityText(a: AvailabilitySummary | undefined): string {
  if (!a) return '';
  if (!a.known) return `${a.required} ${plural(a.required, ['інгредієнт', 'інгредієнти', 'інгредієнтів'])}`;
  if (!a.missing_count) return 'Усе є вдома';
  return `Докупити ${a.missing_count}`;
}
