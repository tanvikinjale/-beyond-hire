import { createContext, useCallback, useContext, useEffect, useState } from "react";

const ToastContext = createContext(null);

/** A short message at the bottom of the screen. Use: const toast = useToast(); toast("Saved"); toast("Oops", true); */
export function ToastProvider({ children }) {
  const [message, setMessage] = useState(null);
  const toast = useCallback((text, isError = false) => setMessage({ text, isError }), []);

  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(null), 3200);
    return () => clearTimeout(timer);
  }, [message]);

  return (
    <ToastContext value={toast}>
      {children}
      <div role="status" className="fixed bottom-6 left-1/2 z-[99] -translate-x-1/2">
        {message && (
          <div
            className={`rounded-control border px-4.5 py-2.5 font-medium shadow-pop ${
              message.isError ? "border-bad/40 bg-[#3b0d18] text-[#fecdd3]" : "border-line-2 bg-[#0f172a] text-white"
            }`}
          >
            {message.text}
          </div>
        )}
      </div>
    </ToastContext>
  );
}

export const useToast = () => useContext(ToastContext);
