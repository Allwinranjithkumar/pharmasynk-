import { useEffect, useState } from 'react';
import { api, errorMessage } from './api';

const EMPTY = { interactions: [], adrs: [], lab_warnings: [], allergy: null, not_checked: [] };

/**
 * Checks the medicines each time they change.
 * status: idle (no medicines), loading, ok or error. Only "ok" means that an
 * empty list stands for "nothing found".
 */
export default function useSafetyCheck(patientId, medications, allergyKey) {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState({});

  const drugs = medications.map((m) => ({ name: m.name || m.generic_name, drugbank_id: m.drugbank_id || null }));
  const request = patientId && drugs.length ? JSON.stringify({ patient_id: patientId, drugs }) : null;
  const key = `${request}|${allergyKey}|${attempt}`;

  useEffect(() => {
    if (!request) return undefined;
    let current = true;
    api.post('/check-prescription', JSON.parse(request))
      .then(({ data }) => current && setAnswer({ key, status: 'ok', ...data }))
      .catch((error) => current && setAnswer({ key, status: 'error', error: errorMessage(error) }));
    return () => { current = false; };
  }, [request, key]);

  const status = !request ? 'idle' : answer.key === key ? answer.status : 'loading';
  return {
    ...EMPTY, ...(status === 'ok' ? answer : {}), status,
    error: status === 'error' ? answer.error : null,
    retry: () => setAttempt(attempt + 1),
  };
}
