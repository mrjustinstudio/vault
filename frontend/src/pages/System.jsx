import { Outlet } from 'react-router';
import SectionTabs from '../tabs.jsx';
import { SYSTEM_SECTIONS } from '../system.js';
import { t } from '../i18n.js';

// System > Status, Tasks, Backup, Updates and Logs, with tabs along the top.
export default function System() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{t('System')}</h1>
      <SectionTabs label={t('System sections')} sections={SYSTEM_SECTIONS} />
      <Outlet />
    </div>
  );
}
