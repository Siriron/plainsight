import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import { ErrorBoundary } from './components/ErrorBoundary';
import { TxLogProvider } from './context/TxLog';
import { WalletProvider } from './context/Wallet';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <WalletProvider>
          <TxLogProvider>
            <App />
          </TxLogProvider>
        </WalletProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>,
);
