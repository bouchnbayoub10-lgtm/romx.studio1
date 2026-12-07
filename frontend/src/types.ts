export type TrackId = 'rom' | 'code' | 'android' | 'windows';
export type MdTimeFilter = 'all' | 'today' | 'week' | 'month';
export type MdSortOrder = 'newest' | 'oldest' | 'name';

export interface ChecklistItem {
  id: string;
  title: string;
  desc: string;
  done: boolean;
}

export interface MdFile {
  name: string;
  content: string;
  updatedAt: number;
}

export interface DeviceItem {
  id: string;
  name: string;
  codename: string;
  chipset: string;
  owned: boolean;
  image: string;
  note: string;
}

export interface ProjectItem {
  id: string;
  track: TrackId;
  deviceId: string;
  deviceSlug?: string;
  slug?: string;
  name: string;
  sourceDevice: string;
  androidVersion: string;
  status: 'in_progress' | 'completed';
  sizeGb: number;
  summaryNote: string;
  checklist: ChecklistItem[];
  mdFiles: MdFile[];
}

export interface StudioStateData {
  devices: DeviceItem[];
  projects: ProjectItem[];
}

export interface BackupEntry {
  name: string;
  size_human: string;
  createdAt: number;
}

export interface AdbDevice {
  serial: string;
  status: string;
  model: string;
  codename: string;
}
