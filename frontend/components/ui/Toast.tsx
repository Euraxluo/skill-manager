import React from 'react';
import { cn } from '../../lib/utils';

interface ToastProps {
  message: string;
  variant?: 'info' | 'error';
}

export const Toast = ({ message, variant = 'info' }: ToastProps) => {
  return (
    <div
      className={cn(
        'pointer-events-none fixed right-4 bottom-4 z-[9999] rounded-md border px-3 py-2 text-xs shadow-lg backdrop-blur',
        variant === 'error'
          ? 'border-red-500/40 bg-red-950/80 text-red-100'
          : 'border-primary/40 bg-[#0F1117]/90 text-text'
      )}
      role="status"
      aria-live="polite"
    >
      {message}
    </div>
  );
};
