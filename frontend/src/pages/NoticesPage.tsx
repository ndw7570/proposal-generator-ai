import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import {
  IxAlert,
  IxBadge,
  IxButton,
  IxCardGrid,
  IxGrid,
  IxInput,
  IxOptionBar,
  IxOptionBarDivider,
  IxOptionBarGroup,
  IxSelect,
  IxToggle,
  type IxGridColumnDef,
} from '@interx/react-components';
import { errorMessage } from '../api/client';
import { fetchNotices, type NoticeQuery } from '../api/notices';
import type { ListedNotice } from '../api/types';

const fieldItems = [
  { value: '', label: '전체' },
  { value: '기술개발(R&D)', label: '기술개발(R&D)' },
  { value: '공동기술개발', label: '공동기술개발' },
  { value: '기술사업화/이전/지도', label: '기술사업화/이전/지도' },
  { value: '스마트공장', label: '스마트공장' },
  { value: '시험/인증', label: '시험/인증' },
];

const columns: IxGridColumnDef<ListedNotice>[] = [
  { property: '공고명', title: '공고명', minWidth: '320px' },
  { property: '소관기관', title: '소관기관', width: '160px' },
  { property: '중분류', title: '분야', width: '140px' },
  { property: '신청기간', title: '신청기간', width: '200px' },
  { property: '등록일', title: '등록일', width: '110px', align: 'center' },
  {
    key: '저장됨',
    title: '저장',
    width: '80px',
    align: 'center',
    cellTemplate: (row) => (row.저장됨 ? <IxBadge color="success" text="저장됨" /> : null),
  },
];

const initialQuery: NoticeQuery = { q: '', field: '', excludeFinance: true };

export function NoticesPage() {
  const navigate = useNavigate();
  const [draft, setDraft] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [items, setItems] = useState<ListedNotice[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const load = useCallback((q: NoticeQuery) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError(null);
    fetchNotices(q, controller.signal)
      .then((result) => {
        setItems(result.공고);
        setTotal(result.전체);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        console.error(reason);
        setError(errorMessage(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
  }, []);

  useEffect(() => {
    load(query);
    return () => abortRef.current?.abort();
  }, [load, query]);

  return (
    <>
      <IxOptionBar
        actions={
          <>
            <IxButton variant="primary" size="xsmall" icon="search" text="조회" onClick={() => setQuery({ ...draft, q: draft.q.trim() })} />
            <IxButton
              variant="tertiary"
              size="xsmall"
              icon="rotate"
              text="초기화"
              onClick={() => {
                setDraft(initialQuery);
                setQuery(initialQuery);
              }}
            />
          </>
        }
      >
        <IxOptionBarGroup label="검색어" inputId="notice-query">
          <IxInput
            id="notice-query"
            size="xsmall"
            width="280px"
            placeholder="공고명 · 기관"
            value={draft.q}
            onChange={(q) => setDraft({ ...draft, q })}
          />
        </IxOptionBarGroup>
        <IxOptionBarGroup label="분야">
          <IxSelect items={fieldItems} value={draft.field} onChange={(field) => setDraft({ ...draft, field })} size="xsmall" width="180px" />
        </IxOptionBarGroup>
        <IxOptionBarDivider />
        <IxToggle
          label="금융 공고 제외"
          size="xsmall"
          checked={draft.excludeFinance}
          onCheckedChange={(excludeFinance) => setDraft({ ...draft, excludeFinance })}
        />
      </IxOptionBar>

      {error && <IxAlert variant="danger" title="공고 목록을 불러오지 못했습니다" message={error} live />}

      <IxCardGrid
        title="공고 목록"
        titleContent={<span aria-live="polite">{`${items.length} / 전체 ${total}건`}</span>}
        customActions={
          <IxButton
            variant="tertiary"
            size="xsmall"
            icon="refresh"
            text="기업마당에서 새로 받기"
            onClick={() => load({ ...query, refresh: true })}
          />
        }
      >
        <IxGrid
          items={items}
          rowKey={(row) => row.공고ID}
          columns={columns}
          size="small"
          loading={loading}
          showPagination
          pageSize={20}
          caption="공고 목록"
          onRowInvoke={(row) => navigate(`/notices/${encodeURIComponent(row.공고ID)}`)}
          onRowClick={(row) => navigate(`/notices/${encodeURIComponent(row.공고ID)}`)}
        />
      </IxCardGrid>
    </>
  );
}
