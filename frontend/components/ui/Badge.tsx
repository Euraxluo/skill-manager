import React from 'react';
import { cn } from '../../lib/utils';

interface BadgeProps {
    variant?: 'default' | 'warning' | 'success' | 'info' | 'danger';
    size?: 'sm' | 'md';
    className?: string;
    children: React.ReactNode;
}

const variantStyles = {
    default: 'bg-primary/20 text-primary border-primary/50',
    warning: 'bg-yellow-500/20 text-yellow-500 border-yellow-500/50',
    success: 'bg-green-500/20 text-green-500 border-green-500/50',
    info: 'bg-blue-500/20 text-blue-500 border-blue-500/50',
    danger: 'bg-red-500/20 text-red-500 border-red-500/50',
};

const sizeStyles = {
    sm: 'text-[10px] px-1.5 py-0.5',
    md: 'text-xs px-2 py-1',
};

export const Badge: React.FC<BadgeProps> = ({
    variant = 'default',
    size = 'sm',
    className,
    children,
}) => {
    return (
        <span
            className={cn(
                'inline-flex items-center rounded border font-medium',
                variantStyles[variant],
                sizeStyles[size],
                className
            )}
        >
            {children}
        </span>
    );
};

export default Badge;
