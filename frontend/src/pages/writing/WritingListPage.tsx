import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { IxAlert, IxBadge, IxButton, IxCardGrid, IxGrid, IxSpinner, type IxGridColumnDef } from '@interx/react-components';
import { errorMessage } from '../../api/client';
import { fetchWritingProjects, type WritingProject } from '../../api/writing';

export function WritingListPage() {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<WritingProject[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchWritingProjects()
      .then(setProjects)
      .catch((reason) => {
        console.error(reason);
        setError(errorMessage(reason));
      });
  }, []);

  const open = (row: WritingProject) => navigate(`/plans/write/${encodeURIComponent(row.공고ID)}/${encodeURIComponent(row.범위)}`);

  const columns: IxGridColumnDef<WritingProject>[] = [
    { key: '공고ID', property: '공고ID', title: '공고', width: '220px' },
    { key: '범위', property: '범위', title: '신청 범위' },
    {
      key: '기준표',
      title: '세부 기준표',
      width: '120px',
      align: 'center',
      cellTemplate: (row) => <IxBadge color={row.기준표상태 === '확정' ? 'success' : 'gray'} text={row.기준표상태 || '없음'} />,
    },
    {
      key: '목차',
      title: '목차',
      width: '100px',
      align: 'center',
      cellTemplate: (row) => <IxBadge color={row.목차상태 === '확정' ? 'success' : 'gray'} text={row.목차상태} />,
    },
    {
      key: '열기',
      title: '',
      width: '88px',
      align: 'center',
      cellTemplate: (row) => <IxButton size="xsmall" variant="secondary" text="열기" onClick={() => open(row)} />,
    },
  ];

  if (error) return <IxAlert variant="danger" message={error} live />;
  if (!projects) return <IxSpinner text="불러오는 중" />;

  return (
    <IxCardGrid
      title="계획서 작성"
      footer={
        <span className="app-text">
          세부 기준표가 있는 사업만 보입니다. 기준표가 확정 전이면 [초안 미리보기]만 쓸 수 있고, 2단계부터는 기준표를 확정해야 열립니다.
        </span>
      }
    >
      <IxGrid caption="사업 목록" items={projects} rowKey={(row) => `${row.공고ID}/${row.범위}`} columns={columns} />
    </IxCardGrid>
  );
}
