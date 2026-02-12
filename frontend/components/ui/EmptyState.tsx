import React from 'react';
import { cn } from '../../lib/utils';

interface EmptyStateProps {
    icon?: React.ReactNode;
    title: string;
    description?: string;
    action?: React.ReactNode;
    className?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
    icon,
    title,
    description,
    action,
    className,
}) => {
    return (
        <div className={cn('flex items-center justify-center h-full p-8', className)}>
            <div className="text-center space-y-4 max-w-md">
                {icon && (
                    <div className="w-16 h-16 mx-auto bg-surface rounded-lg flex items-center justify-center">
                        {icon}
                    </div>
                )}
                <div>
                    <div className="text-lg font-medium text-text mb-2">{title}</div>
                    {description && (
                        <div className="text-sm text-text-muted">{description}</div>
                    )}
                </div>
                {action && <div>{action}</div>}
            </div>
        </div>
    );
};

export default EmptyState;
