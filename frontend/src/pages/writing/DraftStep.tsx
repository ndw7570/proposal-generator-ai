import { useCallback, useEffect, useState } from 'react';
import { IxAlert, IxBadge, IxButton, IxCard, IxCardGrid, IxGrid, IxSpinner, IxTextArea, useIxToast, type IxGridColumnDef } from '@interx/react-components';
import { fetchDrafts, generateDraft, saveDraft, unlockDraft, type DraftsView, type SectionDraft } from '../../api/writing';
import type { StepProps } from './types';

type Slot = DraftsView['섹션'][number];

function stateBadge(draft: SectionDraft | null) {
  if (!draft) return <IxBadge color="gray" text="없음" />;
  if (draft.다시확인) return <IxBadge color="warning" text="다시 확인" />;
  if (draft.잠금) return <IxBadge color="success" text="잠금(사람 고침)" />;
  return <IxBadge color="information" text="AI 초안" />;
}

export function DraftStep({ noticeId, scope, person, onError }: StepProps) {
  const toast = useIxToast();
  const [view, setView] = useState<DraftsView | null>(null);
  const [active, setActive] = useState<Slot | null>(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => {
    const next = await fetchDrafts(noticeId, scope);
    setView(next);
    setActive((current) => {
      const found = current ? (next.섹션.find((s) => s.섹션.번호 === current.섹션.번호) ?? null) : null;
      setText(found?.초안?.본문 ?? '');
      return found;
    });
  }, [noticeId, scope]);

  useEffect(() => {
    reload().catch(onError);
  }, [reload, onError]);

  function choose(slot: Slot | null) {
    setActive(slot);
    setText(slot?.초안?.본문 ?? '');
  }

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    try {
      await action();
      await reload();
      onError(null);
      toast.success(done);
    } catch (reason) {
      onError(reason);
    } finally {
      setBusy(false);
    }
  }

  if (!view) return <IxSpinner text="불러오는 중" />;

  const columns: IxGridColumnDef<Slot>[] = [
    { key: '번호', title: '번호', width: '64px', cellTemplate: (row) => row.섹션.번호 },
    { key: '제목', title: '섹션', cellTemplate: (row) => row.섹션.제목 },
    { key: 'S', title: '연결 S', width: '80px', align: 'center', cellTemplate: (row) => row.섹션.주S },
    { key: '상태', title: '초안', width: '136px', align: 'center', cellTemplate: (row) => stateBadge(row.초안) },
    { key: '시각', title: '생성 시각', width: '168px', cellTemplate: (row) => row.초안?.생성시각 ?? '' },
  ];

  const draft = active?.초안 ?? null;
  const number = active?.섹션.번호 ?? '';

  return (
    <div className="app-stack">
      {view.열림실패.map((failure) => (
        <IxAlert key={failure} variant="warning" message={failure} />
      ))}
      <IxCardGrid
        title="5단계 섹션 초안"
        footer={
          <span className="app-text">
            섹션을 고르고 [초안 생성]을 누르면 로컬 모델이 씁니다(섹션마다 몇 분). 사람이 저장한 초안은 잠겨 다시 생성되지 않습니다.
          </span>
        }
      >
        <IxGrid caption="섹션" items={view.섹션} rowKey={(row) => row.섹션.번호} columns={columns} activeItem={active} onActiveItemChange={choose} />
      </IxCardGrid>

      {active && (
        <IxCard
          title={`${number}. ${active.섹션.제목}`}
          titleContent={stateBadge(draft)}
          headerActions={
            <>
              <IxButton
                variant="tertiary"
                size="xsmall"
                icon="lock-open"
                text="잠금 풀기"
                disabled={busy || !draft?.잠금}
                onClick={() => void run(() => unlockDraft(noticeId, scope, number), '잠금을 풀었습니다')}
              />
              <IxButton
                variant="secondary"
                size="xsmall"
                icon="device-floppy"
                text="저장(잠금)"
                disabled={busy || !text.trim()}
                onClick={() => void run(() => saveDraft(noticeId, scope, number, text, person), '저장하고 잠갔습니다')}
              />
              <IxButton
                variant="primary"
                size="xsmall"
                icon="sparkles"
                text="초안 생성"
                disabled={busy || !!draft?.잠금 || view.열림실패.length > 0}
                onClick={() => void run(() => generateDraft(noticeId, scope, number), '초안을 만들었습니다')}
              />
            </>
          }
        >
          <div className="app-stack">
            {busy && <IxSpinner text="처리 중(초안 생성은 몇 분 걸립니다)" />}
            <IxTextArea size="small" value={text} onChange={setText} autoHeight minRows={12} ariaLabel={`${active.섹션.제목} 본문`} />
            {draft && Object.keys(draft.제외).length > 0 && (
              <p className="app-text">
                제외한 요구:{' '}
                {Object.entries(draft.제외)
                  .map(([rid, reason]) => `${rid}(${reason})`)
                  .join(' · ')}
              </p>
            )}
          </div>
        </IxCard>
      )}
    </div>
  );
}
