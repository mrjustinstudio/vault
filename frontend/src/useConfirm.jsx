import { useCallback, useState } from 'react';
import ConfirmDialog from './ConfirmDialog.jsx';

// const [confirm, dialog] = useConfirm();
// if (!(await confirm({ title, text, action }))) return;
// ...and render {dialog} somewhere in the component. The answer is true for
// the red button, false for Cancel, Esc or a click outside.
export function useConfirm() {
  const [asking, setAsking] = useState(null);

  const confirm = useCallback((question) => new Promise((resolve) => setAsking({ ...question, resolve })), []);

  const answer = (yes) => {
    asking.resolve(yes);
    setAsking(null);
  };

  const dialog = asking ? (
    <ConfirmDialog title={asking.title} action={asking.action} onCancel={() => answer(false)} onConfirm={() => answer(true)}>
      {asking.text}
    </ConfirmDialog>
  ) : null;

  return [confirm, dialog];
}
