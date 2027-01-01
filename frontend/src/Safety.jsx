import { severityOf } from './util';

/** What the check could not do, and allergy matches. Show this wherever results are shown. */
export function SafetyAlerts({ check }) {
  const { status, error, retry, allergy, not_checked: notChecked } = check;
  if (status === 'loading') return <div className="notice notice-info" role="status">Checking...</div>;
  if (status === 'error') {
    return (
      <div className="notice notice-danger" role="alert">
        <strong>The safety check failed. These medicines have NOT been checked.</strong>
        <button onClick={retry}>Try again</button>
        <p>{error}</p>
      </div>
    );
  }
  return (
    <>
      {allergy?.alerts.map((a, i) => (
        <div key={i} className="notice notice-danger" role="alert">
          <strong>Allergy alert: {a.drug_name}</strong>
          <p>{a.detail}</p>
        </div>
      ))}
      {allergy?.status === 'not_asked' && (
        <div className="notice notice-warning">
          <strong>Allergies not checked.</strong> Nobody has recorded whether this patient has allergies. Add this on the Profile tab.
        </div>
      )}
      {allergy?.unmatched?.length > 0 && (
        <div className="notice notice-warning">
          <strong>Check by hand:</strong> these allergies could not be matched to a drug or group: {allergy.unmatched.join(', ')}.
        </div>
      )}
      {notChecked?.length > 0 && (
        <div className="notice notice-warning">
          <strong>Not checked:</strong> these medicines are not in the drug database: {notChecked.join(', ')}.
        </div>
      )}
    </>
  );
}

const GROUPS = [
  ['Contraindicated', 'group-contra', 'severity-contra'],
  ['Major', 'group-major', 'severity-major'],
  ['Moderate', 'group-moderate', 'severity-moderate'],
  ['Minor', 'group-minor', 'severity-minor'],
  ['Severity not rated', 'group-unknown', 'severity-unknown'],
];

export function InteractionList({ interactions }) {
  return GROUPS.map(([title, groupClass, severityClass]) => {
    const group = interactions.filter((i) => severityOf(i).class === severityClass);
    return group.length > 0 && (
      <div key={title} className={`interaction-group ${groupClass}`}>
        <h4 className="group-title">{title} ({group.length})</h4>
        {group.map((i, index) => (
          <div key={index} className={`interaction-card ${severityClass}`}>
            <span className="severity-badge">{severityOf(i).text}</span>
            <strong>{i.drug_1_name} & {i.drug_2_name}</strong>
            <p>{i.description}</p>
            {i.severity_source && <small>Rating: {i.severity_source}</small>}
          </div>
        ))}
      </div>
    );
  });
}

export function LabWarningList({ warnings, isRelevant = () => false }) {
  return warnings.map((w, index) => (
    <div key={index} className={`interaction-card severity-unknown ${isRelevant(w) ? 'relevant-warning' : ''}`}>
      <strong>{w.drug_name}</strong>
      <p>
        <strong>Test:</strong> {w.lab_test_name}<br />
        <strong>Possible effect:</strong> {w.effect}<br />
        {w.description}
      </p>
    </div>
  ));
}
