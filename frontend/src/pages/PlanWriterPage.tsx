import { useState } from 'react';
import { useNavigate } from 'react-router';
import {
  IxBadge,
  IxButton,
  IxCard,
  IxCardGrid,
  IxDataBar,
  IxDescriptionItem,
  IxDescriptionList,
  IxFormGroup,
  IxGrid,
  IxInput,
  IxStepIndicator,
  IxTag,
  IxTagGroup,
  IxTextArea,
  type IxGridColumnDef,
} from '@interx/react-components';
import {
  draftSections,
  executionPhases,
  outlineSections,
  planProjects,
  planSteps,
  type ExecutionPhase,
  type OutlineSection,
} from '../api/planning';
import { PreviewNotice } from '../components/PreviewNotice';

const project = planProjects[0];

const phaseColumns: IxGridColumnDef<ExecutionPhase>[] = [
  { property: '단계', title: '단계', width: '160px' },
  { property: '기간', title: '기간', width: '180px' },
  { property: '할일', title: '할 일', minWidth: '280px' },
  { property: '담당기관', title: '담당', width: '140px' },
];

const outlineColumns: IxGridColumnDef<OutlineSection>[] = [
  { property: '장', title: '목차', minWidth: '220px' },
  { property: '연결항목', title: '연결된 평가 항목', minWidth: '200px' },
  { property: '배점', title: '배점', width: '72px', align: 'right' },
  {
    key: '분량비율',
    title: '분량',
    width: '160px',
    cellTemplate: (row) => <IxDataBar value={Math.round(row.분량비율 * 100)} text={`${Math.round(row.분량비율 * 100)}%`} />,
  },
  { property: '쪽수', title: '권장 쪽수', width: '96px', align: 'right' },
];

function NoticeStep() {
  return (
    <IxCard title="공고와 양식" titleContent={<IxBadge color="success" text="채점표 2개 연결됨" />}>
      <IxDescriptionList columns={2} size="small">
        <IxDescriptionItem label="공고" text={project.공고명} span={2} />
        <IxDescriptionItem label="공고 유형" text="고객향 실증 (수요·공급기업 컨소시엄)" />
        <IxDescriptionItem label="마감일" text={project.마감일} />
        <IxDescriptionItem label="양식" text="사업계획서_양식.hwp (8장)" />
        <IxDescriptionItem label="채점표" text="서면평가 100점 · 발표평가 100점" />
        <IxDescriptionItem label="탈락 위험" text="최근 3년 동일 사업 수혜 없음 · 하드웨어 비중 확인 필요" span={2} />
      </IxDescriptionList>
    </IxCard>
  );
}

function CustomerStep() {
  const [form, setForm] = useState({
    고객사: project.고객사,
    공정: '음료 충전 · 포장 라인 2개',
    문제: '충전 중량 편차로 월 3.2% 재작업',
    레거시: 'MES(자체 개발), PLC 12대, 품질 일지(엑셀)',
    데이터: '노즐 압력, 원료 점도, 라인 속도 - 수집 안 됨 / 중량 - 수기 기록',
  });
  const set = (key: keyof typeof form) => (value: string) => setForm({ ...form, [key]: value });
  return (
    <IxCard title="고객 정보" titleContent={<IxBadge color="gray" text="문서 2건 + 인터뷰 1회" />}>
      <div className="app-grid-2">
        <IxFormGroup label="고객사" inputId="customer" required>
          <IxInput id="customer" size="xsmall" value={form.고객사} onChange={set('고객사')} />
        </IxFormGroup>
        <IxFormGroup label="공정 · 제품" inputId="process">
          <IxInput id="process" size="xsmall" value={form.공정} onChange={set('공정')} />
        </IxFormGroup>
        <IxFormGroup label="페인 포인트" inputId="pain" required hint="숫자로 적을수록 S1 점수가 오릅니다">
          <IxTextArea id="pain" size="xsmall" value={form.문제} onChange={set('문제')} autoHeight minRows={2} />
        </IxFormGroup>
        <IxFormGroup label="레거시 시스템" inputId="legacy">
          <IxTextArea id="legacy" size="xsmall" value={form.레거시} onChange={set('레거시')} autoHeight minRows={2} />
        </IxFormGroup>
        <IxFormGroup label="데이터 포인트 (있음 / 없음)" inputId="data">
          <IxTextArea id="data" size="xsmall" value={form.데이터} onChange={set('데이터')} autoHeight minRows={2} />
        </IxFormGroup>
      </div>
    </IxCard>
  );
}

function SolutionStep() {
  return (
    <IxCardGrid title="해결 구조와 단계별 실행 계획" titleContent={<IxBadge color="information" text="기준 문서: 제조 AI 프레임워크 v3" />}>
      <IxGrid items={executionPhases} rowKey={(row) => row.key} columns={phaseColumns} size="small" caption="단계별 실행 계획" />
    </IxCardGrid>
  );
}

function OutlineStep() {
  return (
    <IxCardGrid title="목차와 분량" titleContent={<IxBadge color="gray" text="총 27쪽 · 배점 비례" />}>
      <IxGrid items={outlineSections} rowKey={(row) => row.key} columns={outlineColumns} size="small" caption="목차와 분량" />
    </IxCardGrid>
  );
}

function DraftStep() {
  const [texts, setTexts] = useState(() => Object.fromEntries(draftSections.map((s) => [s.key, s.본문])));
  return (
    <div className="app-stack">
      {draftSections.map((section) => (
        <IxCard
          key={section.key}
          title={section.제목}
          headerActions={<IxButton variant="tertiary" size="xsmall" icon="sparkles" text="다시 쓰기" />}
        >
          <div className="app-stack">
            <IxTextArea
              size="small"
              value={texts[section.key]}
              onChange={(value) => setTexts({ ...texts, [section.key]: value })}
              autoHeight
              minRows={3}
              ariaLabel={section.제목}
            />
            <div className="app-inline">
              <span className="app-text">근거</span>
              <IxTagGroup size="small">
                {section.근거.map((source) => (
                  <IxTag key={source} text={source} />
                ))}
              </IxTagGroup>
            </div>
          </div>
        </IxCard>
      ))}
    </div>
  );
}

const stepViews = [NoticeStep, CustomerStep, SolutionStep, OutlineStep, DraftStep];

export function PlanWriterPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const StepView = stepViews[step];
  const last = step === planSteps.length - 1;
  return (
    <div className="app-stack">
      <PreviewNotice feature="계획서 작성(F7 ~ F13)" />
      <IxCard
        title={project.이름}
        titleContent={<IxBadge color="information" text={`${project.진행률}%`} />}
        headerActions={
          <>
            <IxButton variant="tertiary" size="xsmall" icon="chevron-left" text="이전" disabled={step === 0} onClick={() => setStep(step - 1)} />
            <IxButton
              variant="primary"
              size="xsmall"
              icon={last ? 'check' : 'chevron-right'}
              text={last ? '사전 채점으로' : '다음'}
              onClick={() => (last ? navigate('/plans/score') : setStep(step + 1))}
            />
          </>
        }
      >
        <IxStepIndicator steps={planSteps} currentStep={step + 1} />
      </IxCard>
      <StepView />
    </div>
  );
}
