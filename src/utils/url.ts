import type { LookItem } from '../types/showroom';

export function resolveLookIndex(looks: LookItem[], lookParam: string | null): number {
  if (!lookParam || looks.length === 0) return 0;
  const exact = looks.findIndex((item) => item.id === lookParam);
  if (exact >= 0) return exact;
  const byLegacy = looks.findIndex((item) => item.legacyIds?.includes(lookParam));
  if (byLegacy >= 0) return byLegacy;
  const byNum = looks.findIndex((item) => item.number === lookParam.padStart(2, '0'));
  if (byNum >= 0) return byNum;
  return 0;
}

export function syncLookUrl(lookId: string): void {
  try {
    const url = new URL(window.location.href);
    url.searchParams.set('look', lookId);
    window.history.replaceState({}, '', url.toString());
  } catch {
    // ignore history errors in sandboxed frames
  }
}

export function inferSplatFormat(urlOrName: string): 'spz' | 'ply' | 'sog' | 'splat' {
  const clean = urlOrName.split('?')[0].split('#')[0].toLowerCase();
  if (clean.endsWith('.spz')) return 'spz';
  if (clean.endsWith('.sog')) return 'sog';
  if (clean.endsWith('.splat')) return 'splat';
  return 'ply';
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function slugifyId(input: string): string {
  const cleaned = input
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 32);
  return cleaned || `look-${Date.now().toString(36)}`;
}
