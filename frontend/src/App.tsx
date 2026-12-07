import { useEffect, useState } from 'react';
import { romxApi } from './api/client';
import { MdViewerModal } from './components/MdViewerModal';
import type { MdSortOrder, MdTimeFilter, ProjectItem, StudioStateData } from './types';
import { filterAndSortMdFiles, formatRelativeTime } from './utils/mdFilter';

export default function App() {
  const [data, setData] = useState<StudioStateData>({ devices: [], projects: [] });
  const [timeFilter, setTimeFilter] = useState<MdTimeFilter>('all');
  const [sortOrder, setSortOrder] = useState<MdSortOrder>('newest');
  const [viewer, setViewer] = useState<{ project: ProjectItem; fileName: string } | null>(null);

  useEffect(() => {
    romxApi.getState().then((res) => {
      if (res.exists && res.data) setData(res.data);
    }).catch(() => {});
  }, []);

  const handleUpdateMd = (projectId: string, fileName: string, content: string) => {
    setData((prev) => {
      const next: StudioStateData = {
        ...prev,
        projects: prev.projects.map((p) =>
          p.id !== projectId
            ? p
            : {
                ...p,
                mdFiles: p.mdFiles.map((f) =>
                  f.name === fileName ? { ...f, content, updatedAt: Date.now() } : f
                ),
              }
        ),
      };
      romxApi.saveState(next).catch(() => {});
      return next;
    });
  };

  const allMd = filterAndSortMdFiles(
    data.projects.flatMap((p) => p.mdFiles.map((f) => ({ ...f, project: p }))),
    timeFilter,
    sortOrder
  );

  const activeFile = viewer
    ? data.projects.find((p) => p.id === viewer.project.id)?.mdFiles.find((f) => f.name === viewer.fileName) || null
    : null;

  return (
    <div dir="rtl" className="min-h-screen bg-[#0b0e14] p-6 text-slate-200">
      <header className="mx-auto mb-6 flex max-w-6xl items-center justify-between">
        <h1 className="text-xl font-extrabold text-white">ROMX Studio (TypeScript + React)</h1>
        <div className="flex gap-2">
          {(['all', 'today', 'week', 'month'] as MdTimeFilter[]).map((tf) => (
            <button
              key={tf}
              onClick={() => setTimeFilter(tf)}
              className={`rounded-lg px-3 py-1 text-xs font-bold ${
                timeFilter === tf ? 'bg-cyan-500 text-slate-950' : 'bg-slate-800 text-slate-300'
              }`}
            >
              {tf === 'all' ? 'الكل' : tf === 'today' ? 'اليوم' : tf === 'week' ? 'أسبوع' : 'شهر'}
            </button>
          ))}
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {allMd.map((item) => (
          <button
            key={`${item.project.id}-${item.name}`}
            onClick={() => setViewer({ project: item.project, fileName: item.name })}
            className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#171d2b] p-4 text-right hover:border-cyan-500/50"
          >
            <div>
              <div className="font-mono text-xs font-bold text-cyan-300" dir="ltr">{item.name}</div>
              <div className="text-[11px] text-slate-400">{item.project.name}</div>
            </div>
            <span className="text-[10px] text-slate-500">{formatRelativeTime(item.updatedAt)}</span>
          </button>
        ))}
      </main>

      <MdViewerModal
        project={viewer?.project || null}
        file={activeFile}
        onClose={() => setViewer(null)}
        onUpdateContent={handleUpdateMd}
        onSendToGemini={() => {}}
      />
    </div>
  );
}
