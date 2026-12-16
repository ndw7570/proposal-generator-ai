import { useState, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import { IxBreadcrumb, IxGnb, IxHeader, IxLayout } from '@interx/react-components';
import { breadcrumbFor, menuCategories } from './menu';
import { useInternalLinks } from './useInternalLinks';

const narrowScreen = '(max-width: 767px)';

export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const [gnbFolded, setGnbFolded] = useState(() => window.matchMedia(narrowScreen).matches);
  const [headerFolded, setHeaderFolded] = useState(false);
  useInternalLinks();

  return (
    <IxLayout
      pageType="scroll"
      gnbFolded={gnbFolded}
      headerFolded={headerFolded}
      gnb={<IxGnb categories={menuCategories} currentPath={location.pathname + location.search} homeRoute="/home" />}
      header={
        <IxHeader
          gnbFolded={gnbFolded}
          onGnbFoldedChange={setGnbFolded}
          folded={headerFolded}
          onFoldedChange={setHeaderFolded}
          breadcrumb={<IxBreadcrumb items={breadcrumbFor(location.pathname)} homeHref="/home" />}
        />
      }
    >
      {children}
    </IxLayout>
  );
}
