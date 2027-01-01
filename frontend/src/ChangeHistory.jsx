import { useEffect, useState } from 'react';
import { api, errorMessage } from './api';
import { parseDate } from './util';

const show = (data) => JSON.stringify(data, null, 2).replace(/[{}[\]",]/g, '').replace(/^\s*\n/gm, '').trim();

function ChangeHistory({ localPatientId }) {
  const [changes, setChanges] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get(`/patient/${localPatientId}/changes`)
      .then((res) => setChanges(res.data))
      .catch((err) => setError(errorMessage(err)));
  }, [localPatientId]);

  if (error) return <div className="notice notice-danger" role="alert">{error}</div>;
  if (!changes) return <p>Loading...</p>;
  return (
    <div>
      <h3>Change History</h3>
      <p>Who changed this patient's records. Deleted records stay readable here. The latest 200 changes are shown.</p>
      {changes.length === 0 && <p>No changes yet.</p>}
      {changes.map((c) => (
        <details key={c.change_id} className="history-card">
          <summary>{parseDate(c.changed_at).toLocaleString()}: <strong>{c.user_name}</strong> {c.action} {c.record_type} #{c.record_id}</summary>
          {c.before_data && <><h4>Before</h4><div className="change-data">{show(c.before_data)}</div></>}
          {c.after_data && <><h4>After</h4><div className="change-data">{show(c.after_data)}</div></>}
        </details>
      ))}
    </div>
  );
}

export default ChangeHistory;
