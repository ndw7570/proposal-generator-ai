import { Navigate, Route, Routes } from 'react-router';
import { AppShell } from './AppShell';
import { CriteriaPage } from '../pages/CriteriaPage';
import { EvidenceCardsPage } from '../pages/EvidenceCardsPage';
import { EvidencePage } from '../pages/EvidencePage';
import { DashboardPage } from '../pages/DashboardPage';
import { GridLabPage } from '../pages/GridLabPage';
import { KnowledgePage } from '../pages/KnowledgePage';
import { NoticeDetailPage } from '../pages/NoticeDetailPage';
import { NoticesPage } from '../pages/NoticesPage';
import { PlanWriterPage } from '../pages/PlanWriterPage';
import { PreScorePage } from '../pages/PreScorePage';
import { UploadAnalysisPage } from '../pages/UploadAnalysisPage';
import { WritingListPage } from '../pages/writing/WritingListPage';
import { WritingPage } from '../pages/writing/WritingPage';
import { isMock } from '../api/client';

export function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Navigate to="/home" replace />} />
        <Route path="/home" element={<DashboardPage />} />
        <Route path="/notices" element={<NoticesPage />} />
        <Route path="/notices/:id" element={<NoticeDetailPage />} />
        <Route path="/analyze" element={<UploadAnalysisPage />} />
        <Route path="/plans/write" element={isMock ? <PlanWriterPage /> : <WritingListPage />} />
        <Route path="/plans/write/sample" element={<PlanWriterPage />} />
        <Route path="/plans/write/:noticeId/:scope" element={<WritingPage />} />
        <Route path="/plans/score" element={<PreScorePage />} />
        <Route path="/plans/criteria/:noticeId" element={<CriteriaPage />} />
        <Route path="/plans/evidence/:noticeId/:scope" element={<EvidencePage />} />
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/evidence/cards" element={<EvidenceCardsPage />} />
        <Route path="/lab/grid" element={<GridLabPage />} />
        <Route path="*" element={<Navigate to="/home" replace />} />
      </Routes>
    </AppShell>
  );
}
