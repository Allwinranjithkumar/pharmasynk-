import axios from 'axios';

const TOKEN = 'pharmasynk-token';

// The session ends when the browser tab closes
export const api = axios.create({ baseURL: '/api' });
export const isSignedIn = () => Boolean(sessionStorage.getItem(TOKEN));

let onSignedOut = () => {};
export const whenSignedOut = (callback) => { onSignedOut = callback; };

api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem(TOKEN);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
api.interceptors.response.use((res) => res, (error) => {
  if (error.response?.status === 401 && isSignedIn()) {
    sessionStorage.removeItem(TOKEN);
    onSignedOut();
  }
  return Promise.reject(error);
});

export async function signIn(username, password) {
  const { data } = await api.post('/login', { username, password });
  sessionStorage.setItem(TOKEN, data.token);
  return data.user;
}

export async function signOut() {
  await api.post('/logout').catch(() => {}); // sign out here even if the server is down
  sessionStorage.removeItem(TOKEN);
  onSignedOut();
}

/** A sentence that can be shown to the user. */
export function errorMessage(error) {
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => (d.msg || '').replace('Value error, ', '')
      + (d.type === 'value_error' ? '' : ` (${d.loc?.at(-1)})`)).join('\n');
  }
  return error.response ? `The server had a problem (${error.response.status}).` : 'The server cannot be reached.';
}

export const showError = (what) => (error) => alert(`${what}\n\n${errorMessage(error)}`);

/**
 * Run send(reason). If the server stops it because of an allergy, show the match
 * and ask for a reason. Returns null if the user decides not to go on.
 */
export async function saveWithAllergyCheck(send) {
  try {
    return await send(null);
  } catch (error) {
    const detail = error.response?.data?.detail;
    if (error.response?.status !== 409 || detail?.code !== 'allergy') throw error;
    const reason = window.prompt(
      `ALLERGY ALERT. Nothing has been saved.\n\n${detail.alerts.map((a) => `${a.drug_name}: ${a.detail}`).join('\n')}`
      + '\n\nTo save anyway, write the reason. It is kept in the change history.',
    );
    return reason?.trim() ? send(reason.trim()) : null;
  }
}

/** Options for the drug search boxes. */
export async function searchDrugs(query) {
  if (query.length < 3) return [];
  try {
    const { data } = await api.get('/search-drugs', { params: { query } });
    return data.map((drug) => ({ label: drug.name, value: drug.drugbank_id, id: drug.drugbank_id, drug }));
  } catch (error) {
    return [{ label: `Search failed. ${errorMessage(error)}`, value: '', isDisabled: true }];
  }
}
