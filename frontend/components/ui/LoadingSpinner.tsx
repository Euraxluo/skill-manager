import React from 'react';
import { cn } from '../../lib/utils';

interface LoadingSpinnerProps {
    size?: 'sm' | 'md' | 'lg';
    className?: string;
    color?: 'primary' | 'white' | 'current';
}

const sizeMap = {
    sm: 'w-4 h-4 border-2',
    md: 'w-6 h-6 border-2',
    lg: 'w-8 h-8 border-3',
};

const colorMap = {
    primary: 'border-primary/30 border-t-primary',
    white: 'border-white/30 border-t-white',
    current: 'border-current/30 border-t-current',
};

export const LoadingSpinner: React.FC<LoadingSpinnerProps> = ({
    size = 'md',
    className,
    color = 'primary'
}) => {
    return (
        <div
            className={cn(
                'rounded-full animate-spin',
                sizeMap[size],
                colorMap[color],
                className
            )}
        />
    );
};

export default LoadingSpinner;
