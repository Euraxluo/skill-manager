import React from 'react';
import { HashRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Layout } from './components/Layout';
import { SkillList } from './pages/SkillList';
import { SkillEditor } from './pages/SkillEditor';
import { OfficePage } from './pages/OfficePage';
import { OfficeUploadPage } from './pages/OfficeUploadPage';

const App = () => {
  return (
    <HashRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<SkillList />} />
        </Route>

        {/* Editor route is outside the main sidebar layout for focus */}
        <Route path="/skill/:id/edit" element={<SkillEditor />} />
        <Route path="/office" element={<OfficePage />} />
        <Route path="/office-upload" element={<OfficeUploadPage />} />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </HashRouter>
  );
};

export default App;