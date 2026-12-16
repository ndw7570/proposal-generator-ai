import { IxBadge, type IxTone } from '@interx/react-components';

const toneByVerdict: Record<string, IxTone> = {
  일치: 'success',
  확인: 'success',
  통과: 'success',
  충족: 'success',
  선정: 'success',
  최신: 'success',
  불일치: 'danger',
  실패: 'danger',
  미충족: 'danger',
  탈락: 'danger',
  의심: 'warning',
  '확인 필요': 'warning',
  '갱신 필요': 'warning',
  판정실패: 'gray',
  '심사 중': 'information',
};

export function VerdictBadge({ verdict }: { verdict: string }) {
  const tone = toneByVerdict[verdict];
  if (!tone) throw new Error(`판정 색이 정해지지 않은 값: ${verdict}`);
  return <IxBadge color={tone} text={verdict} />;
}
