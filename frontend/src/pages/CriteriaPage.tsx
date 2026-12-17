import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useParams } from 'react-router';
import {
  IxAlert,
  IxBadge,
  IxButton,
  IxCard,
  IxCardGrid,
  IxDescriptionItem,
  IxDescriptionList,
  IxGrid,
  IxInput,
  IxSelect,
  IxSpinner,
  useIxDialog,
  useIxToast,
  type IxCardHeaderButton,
  type IxCellError,
  type IxChangeSet,
  type IxGridColumnDef,
  type IxGridHandle,
  type IxGridProps,
} from '@interx/react-components';
import { errorMessage } from '../api/client';
import { confirmCriteria, draftCriteria, fetchCriteria, fetchExit, fetchScopes, saveCriteria } from '../api/criteria';
import type { Criteria, CriteriaGate, CriteriaItem, CriteriaLimits, CriteriaRequirement, GateCode } from '../api/types';

const GATE_CODES: readonly string[] = ['G1', 'G2', 'G3', 'G4', 'G5', '의무'];
const LIMIT_NAMES = ['분량한도', '지원한도', '부담비율', '사업기간'] as const;
const OWNER_OPTIONS = ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9', '기타'].map((value) => ({ value, label: value }));
const CHECK_OPTIONS = [
  { value: '', label: '미확인' },
  { value: '예', label: '예' },
  { value: '아니오', label: '아니오' },
];

interface RequirementRow {
  번호: string;
  문장: string;
  출처: string;
  담당: string;
  관문: string;
  삭제: boolean;
}

interface LimitRow {
  이름: (typeof LIMIT_NAMES)[number];
  값: number | null;
  단위: string;
  원문: string;
  출처: string;
  공고에없음: boolean;
}

class SaveCancelled extends Error {}

function localDate(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}

function toRequirementRow(requirement: CriteriaRequirement): RequirementRow {
  return { ...requirement, 관문: requirement.관문.join(', ') };
}

function parseGates(text: string): GateCode[] | null {
  const codes = text.split(/[,\s]+/).filter(Boolean);
  return codes.every((code) => GATE_CODES.includes(code)) ? (codes as GateCode[]) : null;
}

function toRequirement(row: RequirementRow): CriteriaRequirement {
  const gates = parseGates(row.관문);
  if (!gates) throw new Error(`${row.번호} 의 관문 값이 올바르지 않습니다`);
  return { 번호: row.번호, 문장: row.문장, 출처: row.출처, 담당: row.담당 as CriteriaRequirement['담당'], 관문: gates, 삭제: row.삭제 };
}

function formatNumber(number: number): string {
  return `R${String(number).padStart(2, '0')}`;
}

function highestNumber(requirements: readonly { 번호: string }[]): number {
  return requirements.reduce((highest, r) => Math.max(highest, Number(r.번호.slice(1))), 0);
}

function roundedSum(values: readonly (number | null)[]): number {
  return Math.round(values.reduce<number>((sum, value) => sum + (value ?? 0), 0) * 100) / 100;
}

function toLimitRows(limits: CriteriaLimits): LimitRow[] {
  return LIMIT_NAMES.map((이름) => ({ 이름, ...limits[이름] }));
}

const requirementColumns: IxGridColumnDef<RequirementRow>[] = [
  { property: '번호', title: '번호', width: '72px', frozen: true, editable: false },
  { property: '문장', title: '요구 문장', minWidth: '360px', required: true, multiline: true, textWrap: 'wrap', maxLines: 3, maxLength: 500 },
  { property: '출처', title: '출처', minWidth: '180px', required: true, maxLength: 200 },
  { property: '담당', title: '담당 항목', width: '110px', columnType: 'select', selectOptions: OWNER_OPTIONS, required: true },
  {
    property: '관문',
    title: '관문',
    width: '120px',
    maxLength: 30,
    helpText: 'G1 ~ G5, 의무 중에서 쉼표로 구분해 쓴다. 없으면 비운다.',
  },
];

const itemColumns: IxGridColumnDef<CriteriaItem>[] = [
  { property: '코드', title: '항목', width: '90px', editable: false },
  {
    property: '배점',
    title: '배점',
    width: '120px',
    columnType: 'number',
    numberType: 'decimal',
    align: 'right',
    aggregate: 'sum',
    aggregateFormat: (value) => String(Math.round(Number(value) * 100) / 100),
    helpText: '합계가 100(±0.05)이어야 확정할 수 있다.',
  },
];

const gateColumns: IxGridColumnDef<CriteriaGate>[] = [
  { property: '코드', title: '관문', width: '80px', editable: false },
  { property: '문장', title: '이 공고의 문장', minWidth: '300px', multiline: true, textWrap: 'wrap', maxLines: 3 },
  { property: '통과조건', title: '통과 조건', minWidth: '260px', multiline: true, textWrap: 'wrap', maxLines: 3 },
  { property: '출처', title: '출처', minWidth: '160px' },
  { property: '사람확인', title: '사람 확인', width: '110px', columnType: 'select', selectOptions: CHECK_OPTIONS },
];

const limitColumns: IxGridColumnDef<LimitRow>[] = [
  { property: '이름', title: '한도', width: '110px', editable: false },
  { property: '값', title: '값', width: '100px', columnType: 'number', numberType: 'decimal', align: 'right' },
  { property: '단위', title: '단위', width: '110px', maxLength: 20 },
  { property: '공고에없음', title: '공고에 없음', width: '110px', columnType: 'checkbox' },
  { property: '원문', title: '원문', minWidth: '220px', editable: false, textWrap: 'wrap', maxLines: 2 },
  { property: '출처', title: '출처', minWidth: '160px', editable: false },
];

type BatchGridCardProps<T> = Pick<IxGridProps<T>, 'items' | 'rowKey' | 'columns'> &
  Partial<Omit<IxGridProps<T>, 'items' | 'rowKey' | 'columns' | 'ref'>> & {
    title: string;
    titleContent?: ReactNode;
    footer?: ReactNode;
  };

function BatchGridCard<T>({ title, titleContent, footer, onBatchSave, ...grid }: BatchGridCardProps<T>) {
  const handle = useRef<IxGridHandle<T>>(null);
  const dialog = useIxDialog();
  const toast = useIxToast();
  const [dirty, setDirty] = useState(false);

  const headerButtons: IxCardHeaderButton[] = [
    { key: 'edit', text: '일괄 편집', icon: 'edit', primary: !dirty },
    { key: 'save', text: '저장', icon: 'device-floppy', primary: dirty, disabled: !dirty, disabledReason: '바꾼 것이 없습니다' },
  ];

  function onHeaderButtonClick(button: IxCardHeaderButton) {
    if (!handle.current) throw new Error('표 핸들이 아직 연결되지 않았다');
    if (button.key === 'edit') handle.current.startBatchEdit();
    if (button.key === 'save') void handle.current.saveBatchEdit();
  }

  return (
    <IxCardGrid title={title} titleContent={titleContent} footer={footer} headerButtons={headerButtons} onHeaderButtonClick={onHeaderButtonClick}>
      <IxGrid
        ref={handle}
        caption={title}
        size="small"
        editMode="batch"
        enableCellNavigation
        showHelp
        showPagination={false}
        resizable
        confirm={(request) => dialog.confirm(request.message, request.title)}
        alert={(request) => dialog.alert(request.message, request.title)}
        onError={(error) => {
          if (error instanceof SaveCancelled) return;
          console.error(error);
          toast.error(errorMessage(error));
        }}
        onHasChangesChange={setDirty}
        onBatchSave={onBatchSave}
        {...grid}
      />
    </IxCardGrid>
  );
}

export function CriteriaPage() {
  const { noticeId = '' } = useParams();
  const dialog = useIxDialog();
  const toast = useIxToast();
  const [scopes, setScopes] = useState<string[]>([]);
  const [scope, setScope] = useState<string | null>(null);
  const [newScope, setNewScope] = useState('');
  const [criteria, setCriteria] = useState<Criteria | null>(null);
  const [failures, setFailures] = useState<string[] | null>(null);
  const [confirmer, setConfirmer] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState<'draft' | 'confirm' | null>(null);
  const [requirementErrors, setRequirementErrors] = useState<readonly IxCellError<RequirementRow>[]>([]);
  const issuedNumber = useRef(0);

  const show = useCallback(async (next: Criteria) => {
    setCriteria(next);
    setRequirementErrors([]);
    setFailures(await fetchExit(next.공고ID, next.범위));
  }, []);

  const load = useCallback(
    async (target: string) => {
      try {
        await show(await fetchCriteria(noticeId, target));
      } catch (reason) {
        console.error(reason);
        setError(errorMessage(reason));
      }
    },
    [noticeId, show],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const found = await fetchScopes(noticeId);
      if (cancelled) return;
      setScopes(found);
      if (found.length) {
        setScope(found[0]);
        await load(found[0]);
      }
      setReady(true);
    })().catch((reason: unknown) => {
      console.error(reason);
      setError(errorMessage(reason));
      setReady(true);
    });
    return () => {
      cancelled = true;
    };
  }, [noticeId, load]);

  const requirementRows = useMemo(() => (criteria ? criteria.요구.map(toRequirementRow) : []), [criteria]);
  const limitRows = useMemo(() => (criteria ? toLimitRows(criteria.한도) : []), [criteria]);

  async function persist(next: Criteria) {
    if (criteria?.상태 === '확정') {
      const agreed = await dialog.confirm('확정본을 고치면 새 판(초안)이 생깁니다. 저장할까요?', '확정본 수정');
      if (!agreed) throw new SaveCancelled('저장을 취소했습니다');
    }
    const saved = await saveCriteria(next);
    await show(saved);
    toast.success(`저장했습니다 (판 ${saved.판})`);
  }

  async function saveRequirements(changes: IxChangeSet<RequirementRow>) {
    if (!criteria) throw new Error('기준표가 아직 없습니다');
    const touched = [...changes.added, ...changes.modified];
    const bad = touched.filter((row) => parseGates(row.관문) === null);
    if (bad.length) {
      setRequirementErrors(bad.map((item) => ({ item, columnKey: '관문', message: '관문은 G1 ~ G5, 의무 중에서 쉼표로 구분해 쓰세요' })));
      throw new Error('관문 값이 올바르지 않은 행이 있습니다');
    }
    const replaced = new Map<string, CriteriaRequirement>();
    for (const row of changes.modified) replaced.set(row.번호, toRequirement(row));
    for (const row of changes.deleted) replaced.set(row.번호, { ...toRequirement(row), 삭제: true });
    const kept = criteria.요구.map((r) => replaced.get(r.번호) ?? r);
    await persist({ ...criteria, 요구: [...kept, ...changes.added.map(toRequirement)] });
  }

  async function saveItems(changes: IxChangeSet<CriteriaItem>) {
    if (!criteria) throw new Error('기준표가 아직 없습니다');
    const modified = new Map(changes.modified.map((row) => [row.코드, row]));
    await persist({ ...criteria, 항목: criteria.항목.map((item) => modified.get(item.코드) ?? item) });
  }

  async function saveGates(changes: IxChangeSet<CriteriaGate>) {
    if (!criteria) throw new Error('기준표가 아직 없습니다');
    const modified = new Map(changes.modified.map((row) => [row.코드, row]));
    await persist({ ...criteria, 관문: criteria.관문.map((gate) => modified.get(gate.코드) ?? gate) });
  }

  async function saveLimits(changes: IxChangeSet<LimitRow>) {
    if (!criteria) throw new Error('기준표가 아직 없습니다');
    const next: CriteriaLimits = { ...criteria.한도 };
    for (const { 이름, 값, ...limit } of changes.modified) next[이름] = { ...limit, 값: 값 === undefined || (값 as unknown) === '' ? null : 값 };
    await persist({ ...criteria, 한도: next });
  }

  function newRequirement(): RequirementRow {
    const number = Math.max(highestNumber(criteria?.요구 ?? []), issuedNumber.current) + 1;
    issuedNumber.current = number;
    return { 번호: formatNumber(number), 문장: '', 출처: '', 담당: '기타', 관문: '', 삭제: false };
  }

  async function makeDraft() {
    const target = newScope.trim() || scope;
    if (!target) {
      setError('범위를 고르거나 새 범위 이름을 입력하세요');
      return;
    }
    setBusy('draft');
    setError(null);
    try {
      const drafted = await draftCriteria(noticeId, target);
      setScopes((list) => (list.includes(target) ? list : [...list, target]));
      setScope(target);
      setNewScope('');
      await show(drafted);
      toast.success(`AI 초안을 만들었습니다 (판 ${drafted.판})`);
    } catch (reason) {
      console.error(reason);
      setError(errorMessage(reason));
    } finally {
      setBusy(null);
    }
  }

  async function confirm() {
    if (!criteria) throw new Error('기준표가 아직 없습니다');
    if (!confirmer.trim()) {
      setError('확정자를 입력하세요');
      return;
    }
    setBusy('confirm');
    setError(null);
    try {
      const confirmed = await confirmCriteria(criteria.공고ID, criteria.범위, confirmer.trim(), localDate());
      await show(confirmed);
      toast.success(`확정했습니다 (판 ${confirmed.판})`);
    } catch (reason) {
      console.error(reason);
      setError(errorMessage(reason));
    } finally {
      setBusy(null);
    }
  }

  function chooseScope(target: string) {
    setScope(target);
    setError(null);
    void load(target);
  }

  if (!ready) return <IxSpinner text="불러오는 중" />;

  const liveRequirements = criteria?.요구.filter((r) => !r.삭제).length ?? 0;
  const scoreTotal = criteria ? roundedSum(criteria.항목.map((i) => i.배점)) : 0;

  return (
    <div className="app-stack">
      {error && <IxAlert variant="danger" message={error} live closable onClose={() => setError(null)} />}

      <IxCard
        title={`세부 기준표 · ${noticeId}`}
        titleContent={
          criteria && (
            <>
              <IxBadge color="gray" text={`판 ${criteria.판}`} />
              <IxBadge color={criteria.상태 === '확정' ? 'success' : 'warning'} text={criteria.상태} />
            </>
          )
        }
        headerActions={
          <>
            <IxSelect
              items={scopes.map((s) => ({ value: s, label: s }))}
              value={scope}
              onChange={chooseScope}
              placeholder="범위"
              disabled={scopes.length === 0}
              size="xsmall"
              width="160px"
              ariaLabel="범위"
            />
            <IxInput value={newScope} onChange={setNewScope} placeholder="새 범위 이름" size="xsmall" width="160px" ariaLabel="새 범위 이름" />
            <IxButton
              variant="primary"
              size="xsmall"
              icon="sparkles"
              text="AI 초안 만들기"
              loading={busy === 'draft'}
              disabled={busy !== null && busy !== 'draft'}
              onClick={makeDraft}
            />
          </>
        }
      >
        {criteria ? (
          <IxDescriptionList columns={3} size="small">
            <IxDescriptionItem label="요구 문장" text={`${liveRequirements}개`} />
            <IxDescriptionItem label="관문" text={`${criteria.관문.length}개`} />
            <IxDescriptionItem label="배점 합계" text={`${scoreTotal} / 100`} />
          </IxDescriptionList>
        ) : (
          <p className="app-text">아직 기준표가 없습니다. 범위를 입력하고 [AI 초안 만들기]를 누르세요. 공고 파일을 먼저 가져와야 합니다.</p>
        )}
      </IxCard>

      {criteria && (
        <>
          <IxCard
            title="확정 전 점검"
            titleContent={<IxBadge color={failures?.length ? 'danger' : 'success'} text={failures?.length ? `${failures.length}건 남음` : '통과'} />}
            headerActions={
              criteria.상태 === '확정' ? null : (
                <>
                  <IxInput
                    value={confirmer}
                    onChange={setConfirmer}
                    placeholder="확정자"
                    size="xsmall"
                    width="140px"
                    disabled={failures === null || failures.length > 0}
                    ariaLabel="확정자"
                  />
                  <IxButton
                    variant="primary"
                    size="xsmall"
                    icon="circle-check"
                    text="확정"
                    loading={busy === 'confirm'}
                    disabled={failures === null || failures.length > 0 || (busy !== null && busy !== 'confirm')}
                    onClick={confirm}
                  />
                </>
              )
            }
          >
            <div className="app-stack">
              {criteria.상태 === '확정' && (
                <IxAlert variant="success" message={`확정본입니다 (판 ${criteria.판}, 확정자 ${criteria.확정자}, ${criteria.확정일}). 고치면 새 판(초안)이 생깁니다.`} />
              )}
              {failures?.map((failure) => <IxAlert key={failure} variant="warning" message={failure} />)}
              {failures?.length === 0 && criteria.상태 !== '확정' && (
                <IxAlert variant="success" message="끝 기준을 모두 통과했습니다. 확정자를 입력하고 [확정]을 누르세요." />
              )}
            </div>
          </IxCard>

          <BatchGridCard<RequirementRow>
            title="요구 문장"
            titleContent={<IxBadge color="information" text={`${liveRequirements}개`} />}
            footer={<span className="app-text">행을 지우면 삭제 표시로 바뀌어 흐리게 남고, 번호는 다시 쓰지 않는다. 담당이 「기타」인 행은 오류로 표시한다.</span>}
            items={requirementRows}
            rowKey={(row) => row.번호}
            columns={requirementColumns}
            newItemFactory={newRequirement}
            rowError={(row) => !row.삭제 && row.담당 === '기타'}
            rowDisabled={(row) => row.삭제}
            cellErrors={requirementErrors}
            onCellErrorsChange={setRequirementErrors}
            showFilterRow
            showWrapToggle
            onBatchSave={saveRequirements}
          />

          <div className="app-grid-2">
            <BatchGridCard<CriteriaItem>
              title="배점 (S1 ~ S9)"
              titleContent={<IxBadge color={Math.abs(scoreTotal - 100) > 0.05 ? 'danger' : 'success'} text={`합계 ${scoreTotal}`} />}
              items={criteria.항목}
              rowKey={(row) => row.코드}
              columns={itemColumns}
              allowAdd={false}
              allowDelete={false}
              showTotals
              onBatchSave={saveItems}
            />
            <BatchGridCard<CriteriaGate>
              title="관문"
              titleContent={<IxBadge color="gray" text={`${criteria.관문.length}개`} />}
              items={criteria.관문}
              rowKey={(row) => row.코드}
              columns={gateColumns}
              allowAdd={false}
              allowDelete={false}
              onBatchSave={saveGates}
            />
          </div>

          <BatchGridCard<LimitRow>
            title="한도"
            titleContent={<IxBadge color="gray" text="값이 없으면 「공고에 없음」을 체크" />}
            items={limitRows}
            rowKey={(row) => row.이름}
            columns={limitColumns}
            allowAdd={false}
            allowDelete={false}
            onBatchSave={saveLimits}
          />
        </>
      )}
    </div>
  );
}
