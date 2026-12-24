import { useEffect, useState } from 'react';
import {
  IxAlert,
  IxBadge,
  IxButton,
  IxCard,
  IxCardGrid,
  IxFormGroup,
  IxGrid,
  IxInput,
  IxSelect,
  IxSpinner,
  IxTextArea,
  useIxToast,
  type IxGridColumnDef,
} from '@interx/react-components';
import { confirmToc, fetchToc, saveToc, type ItemCode, type Section, type Toc, type TocView } from '../../api/writing';
import type { StepProps } from './types';

const ITEM_OPTIONS = ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9'].map((code) => ({ value: code, label: code }));

function splitComma(text: string): string[] {
  return text
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean);
}

export function TocStep({ noticeId, scope, person, onError }: StepProps) {
  const toast = useIxToast();
  const [view, setView] = useState<TocView | null>(null);
  const [toc, setToc] = useState<Toc | null>(null);
  const [active, setActive] = useState<Section | null>(null);

  function accept(next: TocView) {
    setView(next);
    setToc(next.목차);
    setActive((current) => (current ? (next.목차.섹션.find((s) => s.번호 === current.번호) ?? null) : null));
  }

  useEffect(() => {
    fetchToc(noticeId, scope).then(accept).catch(onError);
  }, [noticeId, scope, onError]);

  if (!view || !toc) return <IxSpinner text="불러오는 중" />;

  function updateSection(changes: Partial<Section>) {
    if (!toc || !active) return;
    const next = { ...active, ...changes };
    setToc({ ...toc, 섹션: toc.섹션.map((s) => (s.번호 === active.번호 ? next : s)) });
    setActive(next);
  }

  function addSection() {
    if (!toc) return;
    const 번호 = String(Math.max(0, ...toc.섹션.map((s) => Number(s.번호) || 0)) + 1);
    const section: Section = { 번호, 제목: '새 섹션', 주S: 'S1', 부S: [], 요구: [], 쪽수: null, 필수요소: [] };
    setToc({ ...toc, 섹션: [...toc.섹션, section] });
    setActive(section);
  }

  function removeSection() {
    if (!toc || !active) return;
    setToc({ ...toc, 섹션: toc.섹션.filter((s) => s.번호 !== active.번호) });
    setActive(null);
  }

  async function run(action: () => Promise<TocView>, done: string) {
    try {
      accept(await action());
      onError(null);
      toast.success(done);
    } catch (reason) {
      onError(reason);
    }
  }

  const columns: IxGridColumnDef<Section>[] = [
    { key: '번호', property: '번호', title: '번호', width: '64px' },
    { key: '제목', property: '제목', title: '제목' },
    { key: '주S', property: '주S', title: '연결 S', width: '80px', align: 'center' },
    { key: '요구', title: '배정 요구', width: '200px', cellTemplate: (row) => row.요구.join(', ') },
    { key: '쪽수', title: '쪽수', width: '72px', align: 'right', cellTemplate: (row) => (row.쪽수 === null ? '-' : String(row.쪽수)) },
    { key: '필수', title: '필수 요소', width: '88px', align: 'right', cellTemplate: (row) => String(row.필수요소.length) },
  ];

  const confirmed = toc.상태 === '확정';
  const dirty = JSON.stringify(toc) !== JSON.stringify(view.목차);

  return (
    <div className="app-stack">
      <IxCardGrid
        title="2단계 배점 목차"
        titleContent={
          <IxBadge
            color={confirmed ? 'success' : view.저장됨 ? 'gray' : 'information'}
            text={confirmed ? `확정 · ${toc.확정자}` : view.저장됨 ? '저장됨' : 'AI 기본 목차(저장 전)'}
          />
        }
        customActions={
          <>
            <IxButton variant="tertiary" size="xsmall" icon="plus" text="섹션 더하기" onClick={addSection} />
            <IxButton variant="tertiary" size="xsmall" icon="trash" text="섹션 빼기" disabled={!active} onClick={removeSection} />
            <IxButton variant="secondary" size="xsmall" text="목차 저장" onClick={() => void run(() => saveToc(noticeId, scope, toc), '목차를 저장했습니다')} />
            <IxButton
              variant="primary"
              size="xsmall"
              icon="check"
              text="목차 확정"
              disabled={confirmed || dirty}
              title={dirty ? '고친 내용을 먼저 [목차 저장]하세요' : undefined}
              onClick={() => void run(() => confirmToc(noticeId, scope, person), '목차를 확정했습니다')}
            />
          </>
        }
        footer={<span className="app-text">고친 뒤 [목차 저장]을 눌러야 서버에 남습니다. 저장하면 확정이 풀리고, 만든 초안에 「다시 확인」이 붙습니다.</span>}
      >
        <IxGrid caption="목차" items={toc.섹션} rowKey={(row) => row.번호} columns={columns} activeItem={active} onActiveItemChange={setActive} />
      </IxCardGrid>

      {view.다시확인 && <IxAlert variant="warning" message="세부 기준표가 새 판으로 확정됐습니다. 목차의 배정 요구와 분량을 다시 확인하고 저장하세요." />}
      {dirty && <IxAlert variant="information" message="고친 내용이 아직 저장되지 않았습니다. [목차 저장]을 눌러야 확정할 수 있습니다." />}
      {view.자리없는요구.length > 0 && (
        <IxAlert
          variant="warning"
          message={`자리 없는 요구: ${view.자리없는요구.join(', ')}. 섹션의 배정 요구에 넣거나, 보았다고 표시한 뒤 [목차 저장]을 누르세요.`}
        >
          <IxButton
            size="xsmall"
            variant="secondary"
            text={toc.자리없는요구봤음 ? '봤음 풀기' : '봤음'}
            onClick={() => setToc({ ...toc, 자리없는요구봤음: !toc.자리없는요구봤음 })}
          />
        </IxAlert>
      )}
      {view.실패.map((failure) => (
        <IxAlert key={failure} variant="warning" message={failure} />
      ))}

      {active && (
        <IxCard title={`섹션 ${active.번호} 고치기`}>
          <div className="app-grid-2">
            <IxFormGroup label="제목" inputId="toc-title">
              <IxInput id="toc-title" size="xsmall" value={active.제목} onChange={(제목) => updateSection({ 제목 })} />
            </IxFormGroup>
            <IxFormGroup label="연결 S" inputId="toc-item">
              <IxSelect id="toc-item" size="xsmall" items={ITEM_OPTIONS} value={active.주S} onChange={(value) => updateSection({ 주S: value as ItemCode })} />
            </IxFormGroup>
            <IxFormGroup label="배정 요구(쉼표로 구분)" inputId="toc-reqs">
              <IxInput id="toc-reqs" size="xsmall" value={active.요구.join(', ')} onChange={(text) => updateSection({ 요구: splitComma(text) })} />
            </IxFormGroup>
            <IxFormGroup label="목표 쪽수(비우면 없음)" inputId="toc-pages">
              <IxInput
                id="toc-pages"
                size="xsmall"
                value={active.쪽수 === null ? '' : String(active.쪽수)}
                onChange={(text) => updateSection({ 쪽수: text.trim() === '' || Number.isNaN(Number(text)) ? null : Number(text) })}
              />
            </IxFormGroup>
            <IxFormGroup label="필수 요소(한 줄에 하나)" inputId="toc-elements">
              <IxTextArea
                id="toc-elements"
                size="xsmall"
                autoHeight
                minRows={4}
                value={active.필수요소.join('\n')}
                onChange={(text) => updateSection({ 필수요소: text.split('\n').filter((line) => line.trim()) })}
              />
            </IxFormGroup>
          </div>
        </IxCard>
      )}
    </div>
  );
}
