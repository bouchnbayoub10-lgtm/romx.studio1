import type { MdFile, MdSortOrder, MdTimeFilter } from '../types';

export function filterAndSortMdFiles<T extends Pick<MdFile, 'name' | 'updatedAt'>>(
  files: T[],
  timeFilter: MdTimeFilter,
  sortOrder: MdSortOrder
): T[] {
  const now = Date.now();
  const startOfToday = new Date();
  startOfToday.setHours(0, 0, 0, 0);

  const filtered = files.filter((item) => {
    const ts = item.updatedAt || 0;
    if (timeFilter === 'today') return ts >= startOfToday.getTime();
    if (timeFilter === 'week') return now - ts <= 7 * 86_400_000;
    if (timeFilter === 'month') return now - ts <= 30 * 86_400_000;
    return true;
  });

  return [...filtered].sort((a, b) => {
    if (sortOrder === 'oldest') return (a.updatedAt || 0) - (b.updatedAt || 0);
    if (sortOrder === 'name') return a.name.localeCompare(b.name, 'ar');
    return (b.updatedAt || 0) - (a.updatedAt || 0);
  });
}

export function formatRelativeTime(ts?: number): string {
  if (!ts) return 'غير محدد';
  const diff = Date.now() - ts;
  const mins = Math.floor(diff / 60_000);
  if (mins < 1) return 'الآن';
  if (mins < 60) return `منذ ${mins} د`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `منذ ${hrs} س`;
  const days = Math.floor(hrs / 24);
  if (days === 1) return 'أمس';
  if (days < 7) return `منذ ${days} أيام`;
  return new Date(ts).toLocaleDateString('ar-DZ', { month: 'short', day: 'numeric' });
}
