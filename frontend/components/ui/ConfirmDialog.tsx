import React from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';

interface ConfirmDialogProps {
    open: boolean;
    title: string;
    message: string;
    confirmLabel?: string;
    cancelLabel?: string;
    intent?: 'primary' | 'danger';
    onConfirm: () => void;
    onCancel: () => void;
}

export const ConfirmDialog = ({
    open,
    title,
    message,
    confirmLabel,
    cancelLabel,
    intent = 'primary',
    onConfirm,
    onCancel
}: ConfirmDialogProps) => {
    const { t } = useTranslation();
    const finalConfirmLabel = confirmLabel || t('common.confirm');
    const finalCancelLabel = cancelLabel || t('common.cancel');

    if (!open) return null;

    return (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/70 px-4">
            <div className="w-full max-w-md rounded-xl border border-border bg-[#0f1117] p-6 shadow-2xl">
                <h3 className="text-lg font-semibold text-white">{title}</h3>
                <p className="mt-2 text-sm text-text-muted">{message}</p>
                <div className="mt-6 flex justify-end gap-2">
                    <Button variant="secondary" onClick={onCancel}>
                        {finalCancelLabel}
                    </Button>
                    <Button variant={intent === 'danger' ? 'danger' : 'primary'} onClick={onConfirm}>
                        {finalConfirmLabel}
                    </Button>
                </div>
            </div>
        </div>
    );
};
