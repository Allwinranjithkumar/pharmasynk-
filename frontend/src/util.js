/** Server times are in UTC. Show them in the user's own time zone. */
export const parseDate = (value) => new Date(/(Z|[+-]\d\d:?\d\d)$/.test(value) ? value : `${value}Z`);
export const formatDate = (value) => parseDate(value).toLocaleDateString();
export const formatTime = (value) => parseDate(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });

/** Today as YYYY-MM-DD here, not in UTC. */
export const today = () => {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, '0')).join('-');
};

/** [[day, records], ...], newest first. */
export const groupByDay = (records) => {
  const groups = new Map();
  for (const record of [...records].sort((a, b) => parseDate(b.created_at) - parseDate(a.created_at))) {
    const day = parseDate(record.created_at).toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
    groups.set(day, [...(groups.get(day) || []), record]);
  }
  return [...groups];
};

export const createEmptyPrescriptionRow = () => ({
  date: today(), brand_name: '', generic_name: '', drugbank_id: '', dose: '', frequency: '', route: '',
  bf_af: '', time: '', instructions: '',
});

/** "Not asked" and "none" mean different things, so never shorten both to the same words. */
export const allergyText = (patient) => {
  if (patient.allergy_status === 'recorded') return patient.allergies;
  return patient.allergy_status === 'none_known' ? 'No known allergies' : 'Not asked yet';
};

const SEVERITIES = {
  contraindicated: { class: 'severity-contra', text: 'Contraindicated' },
  major: { class: 'severity-major', text: 'Major' },
  moderate: { class: 'severity-moderate', text: 'Moderate' },
  minor: { class: 'severity-minor', text: 'Minor' },
};
/** A rating counts only if we know who made it. Older records have ratings guessed from keywords. */
export const severityOf = (interaction) => (interaction.severity_source && SEVERITIES[interaction.severity])
  || { class: 'severity-unknown', text: 'Severity not rated' };
