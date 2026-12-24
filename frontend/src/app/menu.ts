import type { IxBreadcrumbItem, IxGnbCategory } from '@interx/react-components';

export const menuCategories: IxGnbCategory[] = [
  {
    label: '공고 분석',
    items: [
      { key: 'home', label: '홈', href: '/home' },
      { key: 'notices', label: '공고 목록', href: '/notices' },
      { key: 'upload', label: '직접 올려 분석', href: '/analyze' },
    ],
  },
  {
    label: '계획서',
    items: [
      { key: 'write', label: '계획서 작성', href: '/plans/write' },
      { key: 'score', label: '사전 채점', href: '/plans/score' },
    ],
  },
  {
    label: '지식',
    items: [
      { key: 'knowledge', label: '기준 문서 · 결과', href: '/knowledge' },
      { key: 'evidence-cards', label: '근거 카드', href: '/evidence/cards' },
      { key: 'grid-lab', label: '그리드 기능 모음', href: '/lab/grid' },
    ],
  },
];

export function breadcrumbFor(pathname: string): IxBreadcrumbItem[] {
  if (pathname === '/plans/write/sample') {
    return [{ label: '계획서' }, { label: '계획서 작성', href: '/plans/write' }, { label: '예시 화면' }];
  }
  if (pathname.startsWith('/plans/write/')) {
    return [{ label: '계획서' }, { label: '계획서 작성', href: '/plans/write' }, { label: '사업' }];
  }
  if (pathname.startsWith('/plans/evidence/')) {
    return [{ label: '공고 분석' }, { label: '공고 목록', href: '/notices' }, { label: '자사 근거' }];
  }
  if (pathname.startsWith('/plans/criteria/')) {
    return [{ label: '공고 분석' }, { label: '공고 목록', href: '/notices' }, { label: '세부 기준표' }];
  }
  for (const category of menuCategories) {
    for (const item of category.items) {
      if (item.href === pathname) return [{ label: category.label ?? '' }, { label: item.label }];
      if (item.href && pathname.startsWith(`${item.href}/`)) {
        return [{ label: category.label ?? '' }, { label: item.label, href: item.href }, { label: '공고 상세' }];
      }
    }
  }
  return [];
}
