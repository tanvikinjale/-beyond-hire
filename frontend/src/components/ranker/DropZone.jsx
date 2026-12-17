import { useId, useRef, useState } from "react";

import { useToast } from "../Toast.jsx";
import { eyebrow } from "../ui.jsx";

/** A box to drop files on, or click to choose them. accept is a list such as [".pdf", ".docx"]. */
export default function DropZone({ label, prompt, hint, accept, files, onChange }) {
  const id = useId();
  const input = useRef(null);
  const toast = useToast();
  const [over, setOver] = useState(false);

  function add(list) {
    const chosen = [...list];
    const allowed = chosen.filter((file) => accept.some((ext) => file.name.toLowerCase().endsWith(ext)));
    if (allowed.length < chosen.length) toast(`Only ${accept.join(", ")} files can go here`, true);
    if (allowed.length) onChange([...files, ...allowed]);
  }

  return (
    <div className="mb-4">
      <label htmlFor={id} className={`mb-[7px] block ${eyebrow}`}>{label}</label>
      <input
        ref={input}
        id={id}
        type="file"
        multiple
        accept={accept.join(",")}
        className="hidden"
        onChange={(e) => {
          add(e.target.files);
          e.target.value = ""; // lets the same file be picked again
        }}
      />
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}
        className={`rounded-2xl border-[1.5px] border-dashed transition-colors ${over ? "border-brand bg-brand-soft" : "border-white/16 bg-white/2 hover:border-brand hover:bg-brand-soft"}`}
      >
        <button type="button" onClick={() => input.current.click()} className="w-full rounded-2xl p-6 text-center">
          <span className="mb-1 block font-semibold">{prompt}</span>
          <span className="block text-xs text-ink-3">{hint}</span>
        </button>
        {files.length > 0 && (
          <ul className="max-h-[120px] overflow-auto px-6 pb-4 text-[12.5px] text-ink-2">
            {files.map((file, i) => (
              <li key={i} className="flex gap-2">
                <span className="truncate">📄 {file.name}</span>
                <button type="button" onClick={() => onChange(files.filter((_, n) => n !== i))} aria-label={`Remove ${file.name}`} className="text-link hover:underline">remove</button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
