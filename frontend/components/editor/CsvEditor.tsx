import React, { useMemo, useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import Papa from 'papaparse';
import {
    DataSheetGrid,
    textColumn,
    keyColumn,
} from 'react-datasheet-grid';
import 'react-datasheet-grid/dist/style.css';

interface CsvEditorProps {
    content: string;
    readOnly?: boolean;
    onChange?: (newContent: string) => void;
}

export const CsvEditor: React.FC<CsvEditorProps> = ({ content, readOnly = false, onChange }) => {
    const [data, setData] = useState<any[]>([]);
    const [loading, setLoading] = useState(true);

    // Track if the update is from internal editing to prevent re-parsing
    const isInternalUpdateRef = React.useRef(false);
    const lastContentRef = React.useRef<string>('');

    // Parse CSV content when it changes (but skip if it's from our own onChange)
    useEffect(() => {
        // Skip re-parsing if this update came from internal editing
        if (isInternalUpdateRef.current) {
            isInternalUpdateRef.current = false;
            return;
        }

        // Skip if content hasn't actually changed
        if (content === lastContentRef.current) {
            return;
        }

        lastContentRef.current = content;

        if (!content) {
            setData([]);
            setLoading(false);
            return;
        }

        Papa.parse(content, {
            header: true,
            skipEmptyLines: true,
            complete: (results) => {
                setData(results.data);
                setLoading(false);
            },
            error: (error: any) => {
                console.error('CSV Parsing Error:', error);
                setLoading(false);
            }
        });
    }, [content]);

    // Generate columns based on the first row's keys and content width
    const columns = useMemo(() => {
        if (data.length === 0) return [];
        const keys = Object.keys(data[0]);

        // Calculate appropriate width for each column based on content
        // We sample up to 50 rows to estimate width
        const sampleSize = 50;
        const widthMap: Record<string, number> = {};

        // Helper to calculate visual length (Chinese chars count more)
        const getVisualLength = (str: string) => {
            let len = 0;
            for (let i = 0; i < str.length; i++) {
                // Double-byte characters (like Chinese) count as 1.8 visual units usually,
                // Single-byte counts as 1.
                if (str.charCodeAt(i) > 255) {
                    len += 1.8;
                } else {
                    len += 1;
                }
            }
            return len;
        };

        keys.forEach(key => {
            let maxLen = getVisualLength(key); // Start with header length
            for (let i = 0; i < Math.min(data.length, sampleSize); i++) {
                const val = String(data[i][key] || '');
                const currentLen = getVisualLength(val);
                if (currentLen > maxLen) maxLen = currentLen;
            }
            // Estimate pixels: approx 9px per visual unit + 24px padding. 
            // 9px covers basic font size width.
            widthMap[key] = Math.min(Math.max(Math.ceil(maxLen * 9 + 24), 100), 500);
        });

        return keys.map((key) => ({
            ...keyColumn(key, textColumn),
            title: key,
            minWidth: widthMap[key],
            disabled: readOnly,
        }));
    }, [data, readOnly]);

    const changeTimeoutRef = React.useRef<NodeJS.Timeout | null>(null);

    const handleChange = useCallback((newData: any[]) => {
        setData(newData);

        if (onChange) {
            // Mark this as an internal update to prevent re-parsing loop when the prop comes back
            isInternalUpdateRef.current = true;

            // Debounce the heavy unparse operation
            if (changeTimeoutRef.current) {
                clearTimeout(changeTimeoutRef.current);
            }

            changeTimeoutRef.current = setTimeout(() => {
                // Unparse back to CSV
                const csv = Papa.unparse(newData);
                lastContentRef.current = csv; // Update our cache too
                onChange(csv);
            }, 600);
        }
    }, [onChange]);

    const { t } = useTranslation();
    if (loading) {
        return <div className="w-full h-full p-4 text-text-muted flex items-center justify-center">{t('editor.loadingCsv')}</div>;
    }

    if (!data.length) {
        return <div className="w-full h-full p-4 text-text-muted flex items-center justify-center">{t('editor.emptyCsv')}</div>;
    }

    return (
        <div className="absolute inset-0 overflow-hidden text-[#c9d1d9]
            [--dsg-border-color:#30363d]
            [--dsg-cell-background-color:transparent]
            [--dsg-cell-disabled-background-color:#0d1117]
            [--dsg-header-text-color:#8b949e]
            [--dsg-selection-border-color:#58a6ff]
            [--dsg-selection-background-color:rgba(88,166,255,0.1)]
            
            [&_.dsg-cell-header]:!bg-[#161b22]
            [&_.dsg-cell-header-active]:!bg-[#30363d] [&_.dsg-cell-header-active]:!text-white
            [&_.dsg-corner-indicator]:!bg-[#161b22] [&_.dsg-corner-indicator]:!border-[#30363d]
            [&_.dsg-row-index]:!bg-[#161b22] [&_.dsg-row-index]:!text-[#8b949e] [&_.dsg-row-index]:!border-[#30363d]
            [&_.dsg-cell-gutter-active]:!bg-[#30363d] [&_.dsg-cell-gutter-active]:!text-white
            
            [&_.dsg-container]:!bg-[#0d1117]
            
            [&_.dsg-add-row]:!bg-[#161b22] [&_.dsg-add-row]:!text-[#8b949e]
            [&_.dsg-add-row-btn]:!bg-[#21262d] [&_.dsg-add-row-btn]:!border-[#30363d] [&_.dsg-add-row-btn]:!text-[#c9d1d9] [&_.dsg-add-row-btn]:hover:!bg-[#30363d]
            [&_.dsg-add-row_input]:!bg-[#0d1117] [&_.dsg-add-row_input]:!text-[#c9d1d9] [&_.dsg-add-row_input]:!border-[#30363d] [&_.dsg-add-row_input]:!border
        ">
            <DataSheetGrid
                value={data}
                onChange={handleChange}
                columns={columns}
                lockRows={readOnly}
                disableContextMenu={readOnly}
                style={{ height: '100%' }}
                rowClassName="bg-[#0d1117] text-[#c9d1d9] border-b border-[#30363d]"
            />
        </div>
    );
};
