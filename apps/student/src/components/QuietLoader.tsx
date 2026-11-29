/* A single quiet loader for every background refresh in the shell.
   Used by the AI chat thread and the conversation history so both sides
   enter and leave the loading state together, with the same token-based
   shimmer and no double spinner. */
import { usePresence } from '../lib/motion';
import './quiet-loader.css';

export function QuietLoader({
  visible,
  label = 'در حال بارگذاری…',
  rows = 3,
}: {
  visible: boolean;
  label?: string;
  rows?: number;
}) {
  const { mounted, state } = usePresence(visible, 140);
  if (!mounted) return null;
  return (
    <div className="ds-quiet-loader" data-state={state} role="status" aria-live="polite" aria-label={label}>
      <span className="ds-quiet-loader__spinner" aria-hidden="true" />
      <span className="ds-quiet-loader__label">{label}</span>
      <span className="ds-quiet-loader__bars" aria-hidden="true">
        {Array.from({ length: rows }).map((_, i) => (
          <span key={i} />
        ))}
      </span>
    </div>
  );
}
