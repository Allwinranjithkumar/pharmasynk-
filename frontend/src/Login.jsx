import { useState } from 'react';
import { errorMessage, signIn } from './api';

function Login({ onSignedIn, showDemoLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');
    try {
      onSignedIn(await signIn(username, password));
    } catch (err) {
      setError(errorMessage(err));
      setIsLoading(false);
    }
  };

  return (
    <form className="login-box" onSubmit={handleSubmit}>
      <h1>PharmaSynk</h1>
      <p>Pharmaceutical care support</p>
      {showDemoLogin && (
        <div className="notice notice-info">To try the demo, use <b>demo</b> and <b>demo-pharmacist</b>.</div>
      )}
      <label>Username
        <input type="text" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
      </label>
      <label>Password
        <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && <div className="notice notice-danger" role="alert">{error}</div>}
      <button className="btn-primary" disabled={isLoading}>{isLoading ? 'Signing in...' : 'Sign in'}</button>
    </form>
  );
}

export default Login;
