import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import App from './App.jsx';
import { applyTheme, savedTheme } from './theme.js';
import './index.css';

// Before the first paint, so a light-theme page doesn't flash dark.
applyTheme(savedTheme());

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);
