import { StrictMode, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, MemoryRouter } from 'react-router';
import '@interx/react-components/styles.css';
import './styles/app.css';
import { IxDialogProvider, IxModeProvider, IxToastProvider } from '@interx/react-components';
import { isMock } from './api/client';
import { App } from './app/App';

const root = document.getElementById('root');
if (!root) throw new Error('#root 요소가 없다');

function Router({ children }: { children: ReactNode }) {
  return isMock ? <MemoryRouter initialEntries={[window.location.hash.slice(1) || '/home']}>{children}</MemoryRouter> : <BrowserRouter>{children}</BrowserRouter>;
}

createRoot(root).render(
  <StrictMode>
    <Router>
      <IxModeProvider>
        <IxDialogProvider>
          <IxToastProvider>
            <App />
          </IxToastProvider>
        </IxDialogProvider>
      </IxModeProvider>
    </Router>
  </StrictMode>,
);
