import React from 'react';
import Skeleton from '../../components/ui/Skeleton';

export const EditorSkeleton = () => {
    return (
        <div className="flex flex-col h-screen bg-background text-text">
            {/* Header Skeleton */}
            <header className="h-14 border-b border-border bg-[#0F1117] flex items-center justify-between px-4 z-10 shrink-0">
                <div className="flex items-center gap-4">
                    <Skeleton.Circle className="w-5 h-5" />
                    <div className="flex flex-col gap-1">
                        <Skeleton.Bar className="w-32 h-4" />
                        <Skeleton.Bar className="w-20 h-3" />
                    </div>
                </div>
                <div className="flex items-center gap-2">
                    <Skeleton.Bar className="w-32 h-8" />
                    <Skeleton.Bar className="w-20 h-8" />
                </div>
            </header>

            {/* Main Content Skeleton */}
            <div className="flex-1 overflow-hidden flex bg-[#1E1E1E]">
                {/* Left Sidebar Skeleton */}
                <div className="w-72 flex-shrink-0 bg-[#080b12] border-r border-border p-4 space-y-3">
                    <Skeleton.Bar className="w-full h-6" />
                    <Skeleton.Bar className="w-full h-6" />
                    <Skeleton.Bar className="w-full h-6" />
                    <Skeleton.Rect className="w-full h-40" />
                </div>

                {/* Editor Area Skeleton */}
                <div className="flex-1 p-4 space-y-4">
                    <Skeleton.Bar className="w-48 h-6" />
                    <Skeleton.Rect className="w-full h-64" />
                    <Skeleton.Rect className="w-full h-64" />
                </div>

                {/* Right Sidebar Skeleton */}
                <div className="w-96 bg-[#0F1117] border-l border-border p-4 space-y-4">
                    <Skeleton.Bar className="w-32 h-6" />
                    <Skeleton.Rect className="w-full h-32" />
                    <Skeleton.Bar className="w-full h-6" />
                    <Skeleton.Bar className="w-full h-6" />
                </div>
            </div>
        </div>
    );
};
