import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { OfficeEditor } from './OfficePage';

export function OfficeUploadPage() {
    const { t } = useTranslation();
    const [file, setFile] = useState<File | null>(null);

    const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        if (e.target.files && e.target.files[0]) {
            setFile(e.target.files[0]);
        }
    };

    return (
        <div className="flex flex-col h-screen w-screen overflow-hidden bg-gray-50">
            {/* Top Bar for Upload */}
            <div className="w-full bg-white border-b border-gray-200 px-6 py-4 flex items-center shadow-sm z-10">
                <div className="flex-1">
                    <h1 className="text-lg font-semibold text-gray-800">{t('office.editorDemo')}</h1>
                    <p className="text-sm text-gray-500">{t('office.uploadHint')}</p>
                </div>

                <div className="flex items-center space-x-4">
                    <label className="flex items-center px-4 py-2 bg-blue-600 text-white rounded-lg cursor-pointer hover:bg-blue-700 transition-colors">
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
                        </svg>
                        <span>{t('office.selectFile')}</span>
                        <input
                            type="file"
                            className="hidden"
                            accept=".docx,.xlsx,.pptx,.pdf"
                            onChange={handleFileChange}
                        />
                    </label>
                    {file && (
                        <div className="text-sm px-3 py-1 bg-gray-100 rounded border border-gray-200">
                            {t('office.selected')}: <span className="font-medium">{file.name}</span>
                        </div>
                    )}
                </div>
            </div>

            {/* Main Content Area */}
            <div className="flex-1 relative w-full h-full bg-slate-100">
                {file ? (
                    <OfficeEditor
                        key={`${file.name}-${file.lastModified}`}
                        file={file}
                        mode="edit"
                    />
                ) : (
                    <div className="flex flex-col items-center justify-center h-full text-gray-400">
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-16 w-16 mb-4 opacity-50" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        <p className="text-lg">{t('office.uploadPrompt')}</p>
                    </div>
                )}
            </div>
        </div>
    );
}
