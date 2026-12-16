import { useMemo, useRef, useState } from 'react';
import {
  IxBadge,
  IxCardGrid,
  IxGrid,
  ixCellLookup,
  useIxDialog,
  useIxToast,
  type IxCardHeaderButton,
  type IxCellError,
  type IxChangeSet,
  type IxGridColumnDef,
  type IxGridHandle,
  type IxGroupKey,
  type IxSort,
  type IxTone,
} from '@interx/react-components';
import {
  areaOptions,
  evidenceKinds,
  evidenceRows,
  scoreRows,
  sectionRows,
  type EvidenceRow,
  type ScoreRow,
  type SectionRow,
} from '../api/gridSamples';
import { PreviewNotice } from '../components/PreviewNotice';

const SCORE_LIMIT = 100;

function useDialogBridge() {
  const dialog = useIxDialog();
  const toast = useIxToast();
  return {
    confirm: (r: { message: string; title: string }) => dialog.confirm(r.message, r.title),
    alert: (r: { message: string; title: string }) => dialog.alert(r.message, r.title),
    onError: (error: unknown) => {
      console.error(error);
      toast.error(error instanceof Error ? error.message : String(error));
    },
    toast,
  };
}

function matchesEvidence(item: EvidenceRow, text: string) {
  return item.이름.toLowerCase().includes(text.trim().toLowerCase());
}

const evidenceLookup = ixCellLookup<SectionRow, EvidenceRow>({
  textProperty: '근거명',
  key: (item) => String(item.id),
  text: (item) => item.이름,
  columns: [
    { property: '이름', title: '자료', width: '320px' },
    { property: '종류', title: '종류', width: '90px' },
    { property: '연도', title: '연도', width: '70px' },
  ],
  search: async (query) => {
    const found = evidenceRows.filter((item) => matchesEvidence(item, query.text));
    return { items: found.slice(0, query.limit), hasMore: found.length > query.limit, totalCount: found.length };
  },
  exactMatch: (item, text) => item.이름 === text.trim() || String(item.id) === text.trim(),
  resolve: async (texts) => {
    const map = new Map<string, EvidenceRow>();
    for (const text of texts) {
      const hits = evidenceRows.filter((item) => item.이름 === text.trim() || String(item.id) === text.trim());
      if (hits.length === 1) map.set(text, hits[0]);
    }
    return map;
  },
  minSearchLength: 0,
});

const sectionColumns: IxGridColumnDef<SectionRow>[] = [
  { property: '번호', title: '번호', width: '64px', frozen: true, required: true, maxLength: 6, useNaturalSort: true, sortable: true },
  { property: '제목', title: '목차 제목', minWidth: '220px', frozen: true, required: true, maxLength: 40, sortable: true, filterable: true },
  { property: '영역', title: '심사 영역', width: '110px', columnType: 'select', selectOptions: areaOptions, sortable: true, filterable: true },
  {
    property: '배점',
    title: '배점',
    width: '80px',
    columnType: 'number',
    numberType: 'int',
    required: true,
    sortable: true,
    aggregate: 'sum',
    helpText: `공고 배점표의 점수. 합계가 ${SCORE_LIMIT}점을 넘으면 저장할 때 서버가 거절한다(예시).`,
  },
  {
    property: '쪽수',
    title: '쪽수',
    width: '80px',
    columnType: 'number',
    numberType: 'decimal',
    aggregate: 'sum',
    aggregateFormat: (value) => `${value}쪽`,
    cellEditable: (row) => !row.확정,
  },
  { key: '근거', property: '근거키', title: '자사 근거', minWidth: '240px', columnType: 'lookup', lookup: evidenceLookup, textWrap: 'ellipsis' },
  { property: '마감', title: '초안 마감', width: '120px', columnType: 'date', sortable: true },
  { property: '확정', title: '확정', width: '70px', columnType: 'checkbox', aggregate: 'count', aggregateValue: (rows) => `${rows.filter((r) => r.확정).length}건` },
  { property: '메모', title: '메모', minWidth: '200px', multiline: true, textWrap: 'wrap', maxLines: 2, maxLength: 300 },
];

function SectionGrid() {
  const bridge = useDialogBridge();
  const grid = useRef<IxGridHandle<SectionRow>>(null);
  const [items, setItems] = useState<SectionRow[]>(sectionRows);
  const [cellErrors, setCellErrors] = useState<readonly IxCellError<SectionRow>[]>([]);
  const [dirty, setDirty] = useState(false);
  const nextId = useRef(sectionRows.length + 1);

  const total = items.reduce((sum, row) => sum + (row.배점 ?? 0), 0);

  async function save(changes: IxChangeSet<SectionRow>) {
    const deletedIds = new Set(changes.deleted.map((row) => row.id));
    const modified = new Map(changes.modified.map((row) => [row.id, row]));
    const added = changes.added.map((row) => ({ ...row, id: nextId.current++ }));
    const next = [...items.filter((row) => !deletedIds.has(row.id)).map((row) => modified.get(row.id) ?? row), ...added];
    const nextTotal = next.reduce((sum, row) => sum + (row.배점 ?? 0), 0);
    if (nextTotal > SCORE_LIMIT) {
      const touched = [...changes.modified, ...changes.added];
      setCellErrors(touched.map((item) => ({ item, columnKey: '배점', message: `배점 합계 ${nextTotal}점이 ${SCORE_LIMIT}점을 넘습니다` })));
      void grid.current?.focusFirstCellError();
      throw new Error(`배점 합계가 ${nextTotal}점입니다. ${SCORE_LIMIT}점 안으로 줄이세요`);
    }
    setCellErrors([]);
    setItems(next.sort((a, b) => a.순서 - b.순서));
    bridge.toast.success(`저장: 추가 ${changes.added.length} · 수정 ${changes.modified.length} · 삭제 ${changes.deleted.length}`);
  }

  const headerButtons: IxCardHeaderButton[] = [
    { key: 'edit', text: '일괄 편집', icon: 'edit', primary: !dirty },
    { key: 'save', text: '저장', icon: 'device-floppy', primary: dirty, disabled: !dirty, disabledReason: '바꾼 것이 없습니다' },
    { key: 'error', text: '다음 오류 칸', icon: 'alert-triangle', disabled: cellErrors.length === 0, priority: 1 },
    { key: 'excel', text: '배점만 엑셀로', icon: 'file-spreadsheet', priority: 0 },
  ];

  function onHeaderButtonClick(button: IxCardHeaderButton) {
    const handle = grid.current;
    if (!handle) throw new Error('표 핸들이 아직 연결되지 않았다');
    if (button.key === 'edit') handle.startBatchEdit();
    if (button.key === 'save') void handle.saveBatchEdit();
    if (button.key === 'error') void handle.focusNextCellError();
    if (button.key === 'excel') void handle.exportAsync({ format: 'excel', fileName: '배점표', columns: ['번호', '제목', '영역', '배점'] });
  }

  return (
    <IxCardGrid
      title="① 배점 목차 편집 (엑셀형 일괄 편집)"
      titleContent={<IxBadge color={total > SCORE_LIMIT ? 'danger' : 'success'} text={`배점 합계 ${total} / ${SCORE_LIMIT}`} />}
      headerButtons={headerButtons}
      onHeaderButtonClick={onHeaderButtonClick}
    >
      <IxGrid
        ref={grid}
        caption="배점 목차 편집"
        items={items}
        rowKey={(row) => row.id}
        columns={sectionColumns}
        size="small"
        editMode="batch"
        enableCellNavigation
        showHelp
        newItemFactory={() => ({ id: 0, 순서: 0, 번호: '', 영역: '사업성', 제목: '', 배점: null, 쪽수: null, 근거키: null, 근거명: '', 마감: null, 확정: false, 메모: '' })}
        deleteDenied={(row) => (row.확정 ? '확정한 목차는 지울 수 없습니다. 확정을 먼저 푸세요' : null)}
        sortOrderProperty="순서"
        allowReorder
        cellErrors={cellErrors}
        onCellErrorsChange={setCellErrors}
        confirm={bridge.confirm}
        alert={bridge.alert}
        onBatchSave={save}
        onError={bridge.onError}
        onHasChangesChange={setDirty}
        showFilterRow
        showExport
        exportFormats={['excel', 'csv']}
        exportFileName="배점목차"
        showImport
        showWrapToggle
        resizable
        showColumnMenu
        showRowMenu
        showRowNumber
        showTotals
        showPagination={false}
      />
    </IxCardGrid>
  );
}

const verdictTone: Record<ScoreRow['판정'], IxTone> = { 충족: 'success', '확인 필요': 'warning', 미충족: 'danger', 제외: 'gray' };

const rate = (row: ScoreRow) => (row.배점 ? Math.round((row.득점 / row.배점) * 100) : 0);

const scoreColumns: IxGridColumnDef<ScoreRow>[] = [
  { property: '항목코드', title: '코드', width: '72px', sortable: true, useNaturalSort: true, frozen: true },
  { property: '항목', title: '심사 항목', minWidth: '180px', sortable: true, filterable: true, tooltip: '사업계획서 채점 기준(scoring-standard.md)의 항목' },
  { property: '배점', title: '배점', width: '72px', columnType: 'number', sortable: true, aggregate: 'sum' },
  { property: '득점', title: '득점', width: '72px', columnType: 'number', sortable: true, aggregate: 'sum' },
  {
    key: '득점률',
    title: '득점률',
    width: '90px',
    columnType: 'number',
    align: 'right',
    valueGetter: rate,
    format: (value) => `${value}%`,
    sortable: true,
    aggregateValue: (rows) => {
      const 배점 = rows.reduce((s, r) => s + r.배점, 0);
      return 배점 ? `${Math.round((rows.reduce((s, r) => s + r.득점, 0) / 배점) * 100)}%` : '';
    },
  },
  { key: '판정', property: '판정', title: '판정', width: '100px', align: 'center', sortable: true, cellTemplate: (row) => <IxBadge color={verdictTone[row.판정]} text={row.판정} /> },
  { property: '고칠점', title: '고칠 점', minWidth: '260px', textWrap: 'wrap', maxLines: 3, filterable: true },
];

function ScoreGrid() {
  const [selected, setSelected] = useState<readonly ScoreRow[]>([]);
  const [collapsed, setCollapsed] = useState<readonly IxGroupKey[]>([]);
  const [sort, setSort] = useState<IxSort | null>(null);
  const [wrap, setWrap] = useState(true);
  const toast = useIxToast();

  return (
    <IxCardGrid
      title="② 모의 심사 점수표 (그룹 · 소계 · 선택)"
      titleContent={<IxBadge color="information" text={`고칠 항목 ${selected.length}개 선택`} />}
      footer={<span className="app-text">득점률 50% 미만은 오류 행, 「제외」 판정은 비활성 행으로 보인다. 행을 오른쪽 클릭하면 「고칠 점 목록에 넣기」가 있다.</span>}
    >
      <IxGrid
        caption="모의 심사 점수표"
        items={scoreRows}
        rowKey={(row) => row.id}
        columns={scoreColumns}
        size="small"
        groupBy={(row) => row.영역}
        groupOrder={areaOptions.map((o) => o.value)}
        groupTitle={(key) => `${String(key)} 영역`}
        groupFooterTemplate={(group) => <span className="app-text">{group.title}: 고칠 점 {group.items.filter((r) => r.고칠점).length}건</span>}
        collapsedGroups={collapsed}
        onCollapsedGroupsChange={setCollapsed}
        showGroupTotals
        showTotals
        selectionMode="multiple"
        selectedItems={selected}
        onSelectedItemsChange={setSelected}
        rowSelectable={(row) => row.판정 !== '제외'}
        rowError={(row) => row.판정 !== '제외' && rate(row) < 50}
        rowDisabled={(row) => row.판정 === '제외'}
        sort={sort}
        onSortChange={setSort}
        enableCellNavigation
        showWrapToggle
        wrapEnabled={wrap}
        onWrapEnabledChange={setWrap}
        showFilterRow
        filterRowVisible={false}
        showExport
        exportFormats={['excel']}
        exportFileName="모의심사"
        showColumnMenu
        onColumnVisibleChange={(change) => toast.show(`열 ${change.key ?? change.index} ${change.visible ? '보임' : '숨김'}`)}
        showRowMenu
        rowMenuItems={() => [{ key: 'todo', text: '고칠 점 목록에 넣기', icon: 'list-check' }]}
        onRowMenuItemClick={(click) => toast.success(`${click.rows.map((r) => r.항목코드).join(', ')} 을(를) 고칠 점 목록에 넣었습니다`)}
        resizable
        pageSize={20}
      />
    </IxCardGrid>
  );
}

const evidenceColumns: IxGridColumnDef<EvidenceRow>[] = [
  { property: '이름', title: '자료 이름', minWidth: '260px', required: true, maxLength: 60, sortable: true },
  { property: '종류', title: '종류', width: '110px', columnType: 'select', selectOptions: evidenceKinds, sortable: true },
  { property: '연도', title: '연도', width: '80px', columnType: 'number', numberType: 'int', format: (v) => String(v ?? ''), sortable: true },
  { property: '출처', title: '출처', width: '140px' },
  { property: '핀', title: '핀 고정', width: '80px', columnType: 'checkbox' },
];

function EvidenceGrid() {
  const bridge = useDialogBridge();
  const [items, setItems] = useState<EvidenceRow[]>(evidenceRows);
  const [active, setActive] = useState<EvidenceRow | null>(null);
  const [locked, setLocked] = useState(false);
  const nextId = useRef(evidenceRows.length + 1);
  const pinned = useMemo(() => items.filter((r) => r.핀).length, [items]);

  return (
    <IxCardGrid
      title="③ 자사 근거 자료 (한 행씩 편집 · 순서 끌기)"
      titleContent={<IxBadge color="gray" text={`핀 ${pinned}개${active ? ` · 선택: ${active.이름}` : ''}`} />}
      headerButtons={[{ key: 'lock', text: locked ? '편집 잠금 풀기' : '편집 잠그기', icon: locked ? 'lock-open' : 'lock' }]}
      onHeaderButtonClick={() => setLocked(!locked)}
    >
      <IxGrid
        caption="자사 근거 자료"
        items={items}
        rowKey={(row) => row.id}
        columns={evidenceColumns}
        size="small"
        editMode="inline"
        editingDisabled={locked}
        editingDisabledReason="편집이 잠겨 있습니다"
        newItemFactory={() => ({ id: nextId.current++, 이름: '', 종류: '실적', 연도: new Date().getFullYear(), 출처: '', 핀: false })}
        rowEditable={(row) => row.출처 !== '인증서함'}
        deleteDenied={(row) => (row.핀 ? '핀 고정한 자료는 지울 수 없습니다' : null)}
        confirm={bridge.confirm}
        onError={bridge.onError}
        onRowSave={(row) => {
          setItems((list) => (list.some((r) => r.id === row.id) ? list.map((r) => (r.id === row.id ? row : r)) : [...list, row]));
          bridge.toast.success(`「${row.이름}」 저장`);
        }}
        onRowDelete={(row) => setItems((list) => list.filter((r) => r.id !== row.id))}
        onRowReorder={(reorder) => setItems([...reorder.items])}
        selectionMode="single"
        selectionActivatesRow
        activeItem={active}
        onActiveItemChange={setActive}
        onRowInvoke={(row) => void bridge.alert({ title: '자료 열기', message: `${row.이름} (${row.출처}) 을(를) 엽니다(예시)` })}
        showImport
        onImportCsv={(result) => {
          if (result.status === 'imported') setItems((list) => [...list, ...result.items.map((r) => ({ ...r, id: nextId.current++ }))]);
          bridge.toast.show(result.message, { status: result.status === 'imported' ? 'success' : 'danger' });
        }}
        showExport
        exportFormats={['csv', 'excel']}
        exportFileName="자사근거"
        fitMode="fitContent"
        resizable
        pageSize={5}
      />
    </IxCardGrid>
  );
}

export function GridLabPage() {
  return (
    <div className="app-stack">
      <PreviewNotice feature="배점 목차 · 모의 심사 · 자사 근거 저장" />
      <SectionGrid />
      <ScoreGrid />
      <EvidenceGrid />
    </div>
  );
}
