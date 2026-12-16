import { IxAlert } from '@interx/react-components';

export function PreviewNotice({ feature }: { feature: string }) {
  return (
    <IxAlert
      variant="information"
      title="준비 중인 기능"
      message={`${feature} 기능은 아직 백엔드가 없습니다. 예시 데이터로 화면 구성만 보여 줍니다.`}
    />
  );
}
