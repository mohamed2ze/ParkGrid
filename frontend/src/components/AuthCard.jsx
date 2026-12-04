import { useState } from "react";

export function AuthCard({ onAuthenticated, busy }) {
  const [mode, setMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    if (mode === "register" && fullName.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (mode === "register" && password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    try {
      await onAuthenticated(mode, {
        full_name: fullName.trim(),
        email: email.trim(),
        password,
      });
    } catch (err) {
      setError(err.message || "Authentication failed.");
    }
  }

  function switchMode(nextMode) {
    setMode(nextMode);
    setError("");
  }

  return (
    <section className="card auth-card" aria-labelledby="auth-heading">
      <div className="auth-header">
        <div>
          <h2 id="auth-heading">
            {mode === "login" ? "Driver Sign In" : "Create Driver Account"}
          </h2>
          <p className="muted-text">
            {mode === "login"
              ? "Sign in to reserve an available slot or release your active spot."
              : "Register once to reserve and manage parking slots."}
          </p>
        </div>
        <div className="segmented-tabs" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={mode === "login" ? "tab-btn active" : "tab-btn"}
            onClick={() => switchMode("login")}
          >
            Sign In
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            className={mode === "register" ? "tab-btn active" : "tab-btn"}
            onClick={() => switchMode("register")}
          >
            Register
          </button>
        </div>
      </div>

      <form className="auth-form" onSubmit={handleSubmit}>
        {mode === "register" && (
          <div className="field-group">
            <label htmlFor="auth-full-name">Full Name</label>
            <input
              id="auth-full-name"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Noureen Alaa"
              autoComplete="name"
              required
            />
          </div>
        )}

        <div className="field-group">
          <label htmlFor="auth-email">Email Address</label>
          <input
            id="auth-email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="driver@university.edu"
            autoComplete="email"
            required
          />
        </div>

        <div className="field-group">
          <label htmlFor="auth-password">Password</label>
          <input
            id="auth-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={
              mode === "register" ? "At least 8 characters" : "Enter your password"
            }
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            required
          />
        </div>

        {error && (
          <p className="inline-error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy
            ? "Please wait..."
            : mode === "login"
            ? "Sign In"
            : "Create Account"}
        </button>
      </form>
    </section>
  );
}
