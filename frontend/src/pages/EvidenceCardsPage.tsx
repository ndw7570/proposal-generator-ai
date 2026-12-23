import { useCallback, useEffect, useState } from 'react';
import { IxAlert, IxBadge, IxButton, IxCard, IxCardGrid, IxGrid, IxSpinner, useIxToast, type IxGridColumnDef } from '@interx/react-components';
import { errorMessage } from '../api/client';
import { editCard, fetchEvidenceCards, resolveConflict, type CardState, type EvidenceCards, type LinkedCase } from '../api/evidence';

const CHECK_OPTIONS = [
  { value: '확인 필요', label: '확인 필요' },
  { value: '확인됨', label: '확인됨' },
];
const PERMISSION_OPTIONS = [
  { value: '모름', label: '모름' },
  { value: '예', label: '예' },
  { value: '아니오', label: '아니오' },
];
const LINK_PATTERN = /^([A-Z]{1,2}-\d+)(\(추정\))?$/;

interface ProductRow {
  id: string;
  대표이름: string;
  구분명: string;
  한줄설명: string;
  연결: string;
  확인상태: string;
  편집: CardState;
}

interface CaseRow {
  id: string;
  종류: string;
  주장: string;
  고객: string;
  실명허락: string;
  확인상태: string;
  확인사유: string;
  편집: CardState;
}

interface Conflict {
  cardId: string;
  field: string;
  value: unknown;
}

function linksText(links: readonly LinkedCase[]): string {
  return links.map((link) => (link.추정 ? `${link.id}(추정)` : link.id)).join(', ');
}

function parseLinks(text: string): LinkedCase[] {
  return text
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const match = LINK_PATTERN.exec(part);
      if (!match) throw new Error(`연결 사례 형식이 틀렸습니다: 「${part}」 (예: DS-01, DS-02(추정))`);
      return { id: match[1], 추정: Boolean(match[2]) };
    });
}

function shown(value: unknown): string {
  return Array.isArray(value) ? linksText(value as LinkedCase[]) : String(value);
}

function stateBadge(state: CardState) {
  const conflicts = Object.keys(state.충돌).length;
  if (conflicts) return <IxBadge color="danger" text={`충돌 ${conflicts}`} />;
  return state.고친칸.length ? <IxBadge color="success" text="사람이 고침" /> : null;
}

export function EvidenceCardsPage() {
  const toast = useIxToast();
  const [cards, setCards] = useState<EvidenceCards | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => setCards(await fetchEvidenceCards()), []);

  useEffect(() => {
    load().catch((reason: unknown) => {
      console.error(reason);
      setError(errorMessage(reason));
    });
  }, [load]);

  async function save(cardId: string, changes: Record<string, unknown>) {
    if (!Object.keys(changes).length) return;
    await editCard(cardId, changes);
    await load();
    setError(null);
    toast.success(`${cardId} 를 저장했습니다`);
  }

  async function saveProduct(row: ProductRow) {
    const original = cards?.products.find((p) => p.id === row.id);
    if (!original) throw new Error(`제품 카드가 없습니다: ${row.id}`);
    const changes: Record<string, unknown> = {};
    if (row.대표이름 !== original.대표이름) changes.대표이름 = row.대표이름;
    if (row.확인상태 !== original.확인상태) changes.확인상태 = row.확인상태;
    if (row.연결 !== linksText(original.연결사례)) changes.연결사례 = parseLinks(row.연결);
    await save(row.id, changes);
  }

  async function saveCase(row: CaseRow) {
    const original = cards?.cases.find((c) => c.id === row.id);
    if (!original) throw new Error(`실적·사례 카드가 없습니다: ${row.id}`);
    const changes: Record<string, unknown> = {};
    if (row.실명허락 !== original.실명허락) changes.실명허락 = row.실명허락;
    if (row.확인상태 !== original.확인상태) changes.확인상태 = row.확인상태;
    await save(row.id, changes);
  }

  async function choose(conflict: Conflict, takeNew: boolean) {
    try {
      await resolveConflict(conflict.cardId, conflict.field, takeNew);
      await load();
      setError(null);
      toast.success(`${conflict.cardId} 「${conflict.field}」: ${takeNew ? '새 값을 썼습니다' : '지금 값을 유지했습니다'}`);
    } catch (reason) {
      console.error(reason);
      setError(errorMessage(reason));
    }
  }

  if (!cards) return error ? <IxAlert variant="danger" message={error} /> : <IxSpinner text="불러오는 중" />;

  const productRows: ProductRow[] = cards.products.map((p) => ({
    id: p.id,
    대표이름: p.대표이름,
    구분명: p.구분명,
    한줄설명: p.한줄설명,
    연결: linksText(p.연결사례),
    확인상태: p.확인상태,
    편집: p.편집,
  }));
  const caseRows: CaseRow[] = cards.cases.map((c) => ({
    id: c.id,
    종류: c.종류,
    주장: c.주장,
    고객: c.고객,
    실명허락: c.실명허락,
    확인상태: c.확인상태,
    확인사유: c.확인사유.join(', '),
    편집: c.편집,
  }));
  const conflicts: Conflict[] = [...cards.products, ...cards.cases].flatMap((card) =>
    Object.entries(card.편집.충돌).map(([field, value]) => ({ cardId: card.id, field, value })),
  );
  const current = (conflict: Conflict): unknown => {
    const card = [...cards.products, ...cards.cases].find((c) => c.id === conflict.cardId);
    return card ? (card as unknown as Record<string, unknown>)[conflict.field] : '';
  };

  const productColumns: IxGridColumnDef<ProductRow>[] = [
    { property: 'id', title: 'id', width: '72px', editable: false },
    { property: '대표이름', title: '대표 이름', width: '200px', required: true },
    { property: '구분명', title: '구분', width: '110px', editable: false },
    { property: '한줄설명', title: '한 줄 설명', minWidth: '240px', editable: false },
    { property: '연결', title: '연결 사례 (확정은 「(추정)」을 지움)', width: '240px' },
    { property: '확인상태', title: '확인 상태', width: '110px', columnType: 'select', selectOptions: CHECK_OPTIONS },
    { key: '편집', title: '', width: '100px', align: 'center', editable: false, cellTemplate: (row) => stateBadge(row.편집) },
  ];
  const caseColumns: IxGridColumnDef<CaseRow>[] = [
    { property: 'id', title: 'id', width: '72px', editable: false },
    { property: '종류', title: '종류', width: '64px', editable: false },
    { property: '주장', title: '주장', minWidth: '240px', editable: false },
    { property: '고객', title: '고객(내부용)', width: '160px', editable: false },
    { property: '실명허락', title: '실명 허락', width: '100px', columnType: 'select', selectOptions: PERMISSION_OPTIONS },
    { property: '확인상태', title: '확인 상태', width: '110px', columnType: 'select', selectOptions: CHECK_OPTIONS },
    { property: '확인사유', title: '확인 필요 사유', width: '180px', editable: false },
    { key: '편집', title: '', width: '100px', align: 'center', editable: false, cellTemplate: (row) => stateBadge(row.편집) },
  ];

  return (
    <div className="app-stack">
      {error && <IxAlert variant="danger" message={error} live closable onClose={() => setError(null)} />}

      {conflicts.length > 0 && (
        <IxCard title="다시 넣기 충돌" titleContent={<IxBadge color="danger" text={`${conflicts.length}건`} />}>
          <div className="app-stack">
            <p className="app-text">사람이 고친 칸에 다시 넣은 자료의 값이 다릅니다. 지금 값은 그대로 두었습니다. 칸마다 고르세요.</p>
            {conflicts.map((conflict) => (
              <div key={`${conflict.cardId}-${conflict.field}`} className="app-inline">
                <IxBadge color="gray" text={`${conflict.cardId} · ${conflict.field}`} />
                <span className="app-text">
                  지금: {shown(current(conflict))} / 새 값: {shown(conflict.value)}
                </span>
                <IxButton size="xsmall" variant="secondary" text="지금 값 유지" onClick={() => void choose(conflict, false)} />
                <IxButton size="xsmall" variant="secondary" text="새 값 쓰기" onClick={() => void choose(conflict, true)} />
              </div>
            ))}
          </div>
        </IxCard>
      )}

      <IxCardGrid
        title="제품 카드"
        titleContent={<IxBadge color="gray" text={`${productRows.length}장`} />}
        footer={<span className="app-text">대표 이름 · 연결 사례 · 확인 상태를 고칠 수 있습니다. 고친 칸은 카드를 다시 넣어도 덮어쓰지 않습니다(4-8).</span>}
      >
        <IxGrid caption="제품 카드" items={productRows} rowKey={(row) => row.id} columns={productColumns} size="small" editMode="inline" onRowSave={saveProduct} onError={(e) => setError(errorMessage(e))} />
      </IxCardGrid>

      <IxCardGrid
        title="실적 · 사례 카드"
        titleContent={<IxBadge color="gray" text={`${caseRows.length}장`} />}
        footer={<span className="app-text">실명 허락이 「예」가 아니면 초안에서 고객 이름을 「업종 A사」로 가립니다.</span>}
      >
        <IxGrid caption="실적 · 사례 카드" items={caseRows} rowKey={(row) => row.id} columns={caseColumns} size="small" editMode="inline" onRowSave={saveCase} onError={(e) => setError(errorMessage(e))} />
      </IxCardGrid>
    </div>
  );
}
