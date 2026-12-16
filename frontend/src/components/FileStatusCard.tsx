import { IxCardGrid, IxGrid, type IxGridColumnDef } from '@interx/react-components';
import type { FileStatus } from '../api/types';

const columns: IxGridColumnDef<FileStatus>[] = [
  { property: '파일', title: '파일', minWidth: '240px' },
  { property: '상태', title: '인식 상태', minWidth: '200px' },
  { property: '후보수', title: '채점표 후보', width: '110px', align: 'right' },
];

export function FileStatusCard({ files }: { files: FileStatus[] }) {
  return (
    <IxCardGrid title="파일별 인식 결과">
      <IxGrid items={files} rowKey={(row) => row.파일} columns={columns} size="small" caption="파일별 인식 결과" />
    </IxCardGrid>
  );
}
