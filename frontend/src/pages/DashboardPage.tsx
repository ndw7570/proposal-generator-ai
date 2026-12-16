import { useNavigate } from 'react-router';
import {
  IxCard,
  IxCardGrid,
  IxGrid,
  IxKpiCard,
  IxProgress,
  IxTimeline,
  IxTimelineItem,
  type IxGridColumnDef,
} from '@interx/react-components';
import { activities, planProjects, type PlanProject } from '../api/planning';
import { PreviewNotice } from '../components/PreviewNotice';

const columns: IxGridColumnDef<PlanProject>[] = [
  { property: '이름', title: '계획서', minWidth: '220px' },
  { property: '공고명', title: '공고', minWidth: '240px' },
  { property: '단계', title: '단계', width: '100px', align: 'center' },
  {
    key: '진행률',
    title: '진행률',
    width: '160px',
    cellTemplate: (row) => <IxProgress value={row.진행률} showLabel />,
  },
  { property: '마감일', title: '마감일', width: '110px', align: 'center' },
];

export function DashboardPage() {
  const navigate = useNavigate();
  return (
    <div className="app-stack">
      <PreviewNotice feature="홈 요약" />
      <div className="app-kpis">
        <IxKpiCard label="저장한 공고" value="12" unit="건" trend="+3" />
        <IxKpiCard label="분석한 채점표" value="27" unit="개" trend="+5" />
        <IxKpiCard label="작성 중 계획서" value={String(planProjects.length)} unit="건" />
        <IxKpiCard label="7일 안 마감" value="1" unit="건" tone="warning" />
      </div>
      <div className="app-grid-main-side">
        <IxCardGrid title="작성 중인 계획서">
          <IxGrid
            items={planProjects}
            rowKey={(row) => row.id}
            columns={columns}
            size="small"
            caption="작성 중인 계획서"
            onRowClick={() => navigate('/plans/write')}
          />
        </IxCardGrid>
        <IxCard title="최근 활동">
          <IxTimeline>
            {activities.map((a) => (
              <IxTimelineItem key={a.time} time={a.time} title={a.title} tone={a.tone}>
                {a.text}
              </IxTimelineItem>
            ))}
          </IxTimeline>
        </IxCard>
      </div>
    </div>
  );
}
