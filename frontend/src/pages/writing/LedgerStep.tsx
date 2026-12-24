import { useEffect, useState } from 'react';
import {
  IxAlert,
  IxBadge,
  IxButton,
  IxCard,
  IxCardGrid,
  IxFileUpload,
  IxGrid,
  IxInput,
  IxSelect,
  IxSpinner,
  IxTag,
  IxTagGroup,
  useIxDialog,
  useIxToast,
  type IxGridColumnDef,
} from '@interx/react-components';
import {
  addLedgerRow,
  confirmLedgerRow,
  deleteLedgerRow,
  fetchLedger,
  uploadLedgerFiles,
  type LedgerKind,
  type LedgerRow,
  type LedgerStatus,
  type LedgerView,
} from '../../api/writing';
import type { StepProps } from './types';

const KIND_FILTER = ['전체', '현황', '계획', '목표'].map((value) => ({ value, label: value }));
const UPLOAD_KINDS = [
  { value: '현황', label: '고객 자료(현황)' },
  { value: '계획', label: '사업 구상(계획)' },
];
const KINDS = ['현황', '계획', '목표'].map((value) => ({ value, label: value }));
const ENTRY_STATUS = [
  { value: '확인됨', label: '값 있음' },
  { value: 'NEEDS DATA', label: 'NEEDS DATA' },
];
const STATUS_COLOR: Record<LedgerStatus, 'success' | 'warning' | 'danger' | 'gray'> = {
  확인됨: 'success',
  'AI 추출 · 미확인': 'warning',
  'NEEDS DATA': 'gray',
  충돌: 'danger',
};
const EMPTY_ENTRY = { 종류: '계획' as LedgerKind, 구분: '실행', 이름: '', 값: '', 단위: '', 수행기관: '', 연차: '', 상태: '확인됨' as LedgerStatus };

export function LedgerStep({ noticeId, scope, person, onError }: StepProps) {
  const toast = useIxToast();
  const dialog = useIxDialog();
  const [view, setView] = useState<LedgerView | null>(null);
  const [filter, setFilter] = useState('전체');
  const [uploadKind, setUploadKind] = useState<'현황' | '계획'>('현황');
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [entry, setEntry] = useState(EMPTY_ENTRY);

  useEffect(() => {
    fetchLedger(noticeId, scope).then(setView).catch(onError);
  }, [noticeId, scope, onError]);

  async function run(action: () => Promise<LedgerView>, done: string) {
    setBusy(true);
    try {
      setView(await action());
      onError(null);
      toast.success(done);
    } catch (reason) {
      onError(reason);
    } finally {
      setBusy(false);
    }
  }

  async function remove(row: LedgerRow) {
    if (!(await dialog.confirm(`${row.id} 「${row.이름}」 줄을 지울까요? 번호는 다시 쓰지 않습니다.`, '장부 줄 지우기'))) return;
    void run(() => deleteLedgerRow(noticeId, scope, row.id), `${row.id} 를 지웠습니다`);
  }

  function upload() {
    void run(async () => {
      const next = await uploadLedgerFiles(noticeId, scope, uploadKind, files);
      setFiles([]);
      return next;
    }, '자료에서 빈칸을 뽑았습니다. 줄마다 확인하세요');
  }

  function addEntry() {
    void run(async () => {
      const next = await addLedgerRow(noticeId, scope, { ...entry, 입력자: person });
      setEntry({ ...EMPTY_ENTRY, 종류: entry.종류, 구분: entry.구분 });
      return next;
    }, '줄을 더했습니다');
  }

  if (!view) return <IxSpinner text="불러오는 중" />;

  const rows = view.줄.filter((r) => filter === '전체' || r.종류 === filter);
  const count = (status: LedgerStatus) => view.줄.filter((r) => r.상태 === status).length;
  const set = (key: keyof typeof EMPTY_ENTRY) => (value: string) => setEntry({ ...entry, [key]: value });

  const columns: IxGridColumnDef<LedgerRow>[] = [
    { key: 'id', property: 'id', title: 'id', width: '64px' },
    { key: '종류', property: '종류', title: '종류', width: '64px', align: 'center' },
    { key: '구분', property: '구분', title: '구분', width: '72px', align: 'center' },
    { key: '이름', property: '이름', title: '빈칸 · 내용' },
    { key: '값', title: '값', width: '120px', cellTemplate: (row) => [row.값, row.단위].filter(Boolean).join(' ') },
    { key: '수행기관', property: '수행기관', title: '수행기관', width: '100px' },
    { key: '연차', property: '연차', title: '연차', width: '72px' },
    { key: '출처', title: '출처', width: '160px', cellTemplate: (row) => row.출처 },
    { key: '상태', title: '상태', width: '128px', align: 'center', cellTemplate: (row) => <IxBadge color={STATUS_COLOR[row.상태]} text={row.상태} /> },
    {
      key: '동작',
      title: '',
      width: '136px',
      align: 'center',
      cellTemplate: (row) => (
        <div className="app-inline">
          <IxButton
            size="xsmall"
            variant="secondary"
            text="확인"
            disabled={busy || row.상태 === '확인됨' || row.상태 === 'NEEDS DATA'}
            onClick={() => void run(() => confirmLedgerRow(noticeId, scope, row.id, person), `${row.id} 를 확인했습니다`)}
          />
          <IxButton size="xsmall" variant="tertiary" text="지우기" disabled={busy} onClick={() => void remove(row)} />
        </div>
      ),
    },
  ];

  return (
    <div className="app-stack">
      <IxCard
        title="3단계 고객 자료 · 사업 구상 올리기"
        titleContent={<IxBadge color="gray" text="기밀(S) · 로컬 모델만" />}
        headerActions={<IxButton variant="primary" size="xsmall" icon="upload" text="올려 빈칸 뽑기" disabled={busy || files.length === 0} onClick={upload} />}
      >
        <div className="app-stack">
          <div className="app-inline">
            <IxSelect
              size="xsmall"
              items={UPLOAD_KINDS}
              value={uploadKind}
              onChange={(value) => setUploadKind(value as '현황' | '계획')}
              ariaLabel="자료 종류"
            />
            <IxFileUpload
              accept=".pdf,.hwp,.hwpx,.txt,.md"
              multiple
              size="xsmall"
              text="파일 고르기"
              onFilesChange={(picked) => setFiles([...files, ...picked])}
            />
          </div>
          {files.length > 0 && (
            <IxTagGroup size="small">
              {files.map((file) => (
                <IxTag key={file.name} text={file.name} onRemove={() => setFiles(files.filter((f) => f !== file))} />
              ))}
            </IxTagGroup>
          )}
          {busy && <IxSpinner text="로컬 모델이 자료를 읽는 중(파일마다 몇 분)" />}
          <p className="app-text">pdf · hwp · hwpx · txt · md 를 읽습니다. docx · xlsx 는 아직 못 읽으니 pdf 나 txt 로 바꿔 올리세요.</p>
        </div>
      </IxCard>

      <IxCardGrid
        title="빈칸 장부"
        titleContent={
          <div className="app-inline">
            <IxBadge color="warning" text={`미확인 ${count('AI 추출 · 미확인')}`} />
            <IxBadge color="danger" text={`충돌 ${count('충돌')}`} />
            <IxBadge color="gray" text={`NEEDS DATA ${count('NEEDS DATA')}`} />
          </div>
        }
        customActions={<IxSelect size="xsmall" items={KIND_FILTER} value={filter} onChange={setFilter} ariaLabel="종류 거르기" />}
        footer={
          <span className="app-text">
            현황은 고객 자료, 계획은 사업 구상에서만 채웁니다. 목표는 담당자가 직접 넣습니다. 충돌 줄은 맞는 쪽만 남기고 지운 뒤 확인하세요.
          </span>
        }
      >
        <IxGrid caption="빈칸 장부" items={rows} rowKey={(row) => row.id} columns={columns} />
      </IxCardGrid>

      <IxCard
        title="직접 넣기"
        headerActions={<IxButton variant="secondary" size="xsmall" icon="plus" text="줄 더하기" disabled={busy || !entry.이름.trim()} onClick={addEntry} />}
      >
        <div className="app-inline">
          <IxSelect size="xsmall" items={KINDS} value={entry.종류} onChange={(value) => setEntry({ ...entry, 종류: value as LedgerKind })} ariaLabel="종류" />
          <IxInput size="xsmall" width="96px" value={entry.구분} onChange={set('구분')} placeholder="구분(실행 · 제외 · 값 …)" ariaLabel="구분" />
          <IxInput size="xsmall" width="240px" value={entry.이름} onChange={set('이름')} placeholder="빈칸 이름 · 실행 항목" ariaLabel="이름" />
          <IxInput size="xsmall" width="96px" value={entry.값} onChange={set('값')} placeholder="값" ariaLabel="값" />
          <IxInput size="xsmall" width="72px" value={entry.단위} onChange={set('단위')} placeholder="단위" ariaLabel="단위" />
          <IxInput size="xsmall" width="120px" value={entry.수행기관} onChange={set('수행기관')} placeholder="수행기관" ariaLabel="수행기관" />
          <IxInput size="xsmall" width="88px" value={entry.연차} onChange={set('연차')} placeholder="연차" ariaLabel="연차" />
          <IxSelect
            size="xsmall"
            items={ENTRY_STATUS}
            value={entry.상태}
            onChange={(value) => setEntry({ ...entry, 상태: value as LedgerStatus })}
            ariaLabel="상태"
          />
        </div>
      </IxCard>

      {view.실패.map((failure) => (
        <IxAlert key={failure} variant="warning" message={failure} />
      ))}
    </div>
  );
}
