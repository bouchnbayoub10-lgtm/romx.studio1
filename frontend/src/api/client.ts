import type { AdbDevice, BackupEntry, StudioStateData } from '../types';

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${url}`);
  }
  return res.json() as Promise<T>;
}

export const romxApi = {
  getState: () => jsonFetch<{ exists: boolean; data: StudioStateData | null }>('/api/state'),
  saveState: (data: StudioStateData) =>
    jsonFetch<{ status: string; savedAt: number }>('/api/state', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  listBackups: () => jsonFetch<{ backups: BackupEntry[] }>('/api/backup/list'),
  createBackup: () =>
    jsonFetch<{ status: string; name: string; size_human: string }>('/api/backup/create', {
      method: 'POST',
    }),
  getAdbDevices: () => jsonFetch<{ available: boolean; devices: AdbDevice[] }>('/api/adb/devices'),
  openGoogleProfile: (slot: number, service: 'gemini' | 'drive') =>
    jsonFetch<{ status: string }>('/api/profiles/open', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slot, service }),
    }),
};
