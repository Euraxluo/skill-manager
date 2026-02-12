import React from 'react';
import { cn } from '../../lib/utils';

interface SkeletonProps {
    className?: string;
    animate?: boolean;
}

export const SkeletonBar: React.FC<SkeletonProps> = ({ className, animate = true }) => {
    return (
        <div
            className={cn(
                'h-4 bg-surface rounded',
                animate && 'animate-pulse',
                className
            )}
        />
    );
};

export const SkeletonCircle: React.FC<SkeletonProps> = ({ className, animate = true }) => {
    return (
        <div
            className={cn(
                'w-10 h-10 bg-surface rounded-full',
                animate && 'animate-pulse',
                className
            )}
        />
    );
};

export const SkeletonRect: React.FC<SkeletonProps> = ({ className, animate = true }) => {
    return (
        <div
            className={cn(
                'w-full h-32 bg-surface rounded-lg',
                animate && 'animate-pulse',
                className
            )}
        />
    );
};

export const SkeletonText: React.FC<SkeletonProps & { lines?: number }> = ({
    className,
    animate = true,
    lines = 3
}) => {
    return (
        <div className={cn('space-y-2', className)}>
            {Array.from({ length: lines }).map((_, i) => (
                <div
                    key={i}
                    className={cn(
                        'h-3 bg-surface rounded',
                        animate && 'animate-pulse',
                        i === lines - 1 && 'w-4/5' // Last line is shorter
                    )}
                />
            ))}
        </div>
    );
};

// Default export as a compound component
const Skeleton = {
    Bar: SkeletonBar,
    Circle: SkeletonCircle,
    Rect: SkeletonRect,
    Text: SkeletonText,
};

export default Skeleton;
