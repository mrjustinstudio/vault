import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import App from './App.jsx';
import { siteBase } from './base.js';
import { setLanguage, startingLanguage } from './i18n.js';
import { applyTheme, savedTheme } from './theme.js';
import './index.css';

// Before the first paint, so a light-theme page doesn't flash dark.
applyTheme(savedTheme());

// The words come in the last language used here (or the browser's) from
// the first page; signing in switches to the person's own.
setLanguage(startingLanguage(), { remember: false }).finally(() => {
  ReactDOM.createRoot(document.getElementById('root')).render(
    <React.StrictMode>
      <BrowserRouter basename={siteBase() || '/'}>
        <App />
      </BrowserRouter>
    </React.StrictMode>,
  );
});
