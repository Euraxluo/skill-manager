import React, { forwardRef } from 'react';
import { cn } from '../../lib/utils';

interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
    error?: boolean;
    icon?: React.ReactNode;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
    ({ className, error, icon, ...props }, ref) => {
        return (
            <div className="relative">
                {icon && (
                    <div className="absolute left-2 top-1/2 -translate-y-1/2 text-text-muted">
                        {icon}
                    </div>
                )}
                <input
                    ref={ref}
                    className={cn(
                        'w-full bg-surface border rounded px-2 py-1.5 text-xs text-text',
                        'focus:border-primary focus:outline-none transition-colors',
                        'placeholder:text-text-muted',
                        error && 'border-red-500 focus:border-red-500',
                        icon && 'pl-8',
                        className
                    )}
                    {...props}
                />
            </div>
        );
    }
);

Input.displayName = 'Input';

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
    error?: boolean;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
    ({ className, error, ...props }, ref) => {
        return (
            <textarea
                ref={ref}
                className={cn(
                    'w-full bg-surface border rounded p-2 text-xs text-text',
                    'focus:border-primary focus:outline-none transition-colors',
                    'placeholder:text-text-muted resize-none',
                    error && 'border-red-500 focus:border-red-500',
                    className
                )}
                {...props}
            />
        );
    }
);

Textarea.displayName = 'Textarea';

interface SearchInputProps extends Omit<InputProps, 'icon'> {
    onClear?: () => void;
}

export const SearchInput: React.FC<SearchInputProps> = ({ onClear, ...props }) => {
    return (
        <Input
            {...props}
            icon={
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                </svg>
            }
        />
    );
};

export default Input;
