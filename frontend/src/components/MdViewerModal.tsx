import { useState } from 'react';
import type { MdFile, ProjectItem } from '../types';
import { formatRelativeTime } from '../utils/mdFilter';

interface MdViewerModalProps {
  project: ProjectItem | null;
  file: MdFile | null;
  onClose: () => void;
  onUpdateContent: (projectId: string, fileName: string, content: string) => void;
  onSendToGemini: (projectId: string) => void;
}

export function MdViewerModal({
  project,
  file,
  onClose,
  onUpdateContent,
  onSendToGemini,
}: MdViewerModalProps) {
  const [mode, setMode] = useState<'read' | 'edit'>('read');

  if (!project || !file) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="w-full max-w-3xl rounded-2xl border border-slate-700/60 bg-[#131823] p-6 space-y-4 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm font-extrabold text-cyan-300" dir="ltr">
                {file.name}
              </span>
              <span className="rounded-md bg-slate-800 px-2 py-0.5 text-[10px] font-bold text-slate-400">
                {formatRelativeTime(file.updatedAt)}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-0.5">{project.name}</p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMode(mode === 'read' ? 'edit' : 'read')}
              className="rounded-lg bg-cyan-500 px-3 py-1 text-xs font-bold text-slate-950"
            >
              {mode === 'read' ? 'وضع التعديل' : 'وضع القراءة'}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg px-2 py-1 text-xs text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              إغلاق
            </button>
          </div>
        </div>

        {mode === 'edit' ? (
          <textarea
            value={file.content}
            onChange={(e) => onUpdateContent(project.id, file.name, e.target.value)}
            className="h-80 w-full resize-none rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          />
        ) : (
          <pre className="h-80 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs leading-relaxed text-slate-200">
            {file.content}
          </pre>
        )}

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={() => {
              onClose();
              onSendToGemini(project.id);
            }}
            className="rounded-xl bg-gradient-to-l from-violet-600 to-cyan-600 px-4 py-2 text-xs font-extrabold text-white"
          >
            إرسال إلى Gemini
          </button>
        </div>
      </div>
    </div>
  );
}
