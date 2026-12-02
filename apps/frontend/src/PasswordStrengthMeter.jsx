import { estimatePasswordStrength } from "./passwordStrength.js";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "./api.js";

export default function PasswordStrengthMeter({ password, id = "password-strength" }) {
  if (!password) return null;
  const estimate = estimatePasswordStrength(password, {
    minLength: PASSWORD_MIN_LENGTH,
    maxLength: PASSWORD_MAX_LENGTH,
  });
  const tipsId = `${id}-tips`;

  return (
    <div className="password-strength" id={id}>
      <p className="password-strength-row" role="status" aria-live="polite">
        <span className="muted small">Estimated strength: </span>
        <span className={`password-strength-label score-${estimate.score}`}>
          {estimate.label || "—"}
        </span>
        <span className="muted small">
          {" "}
          · Requirement:{" "}
          {estimate.meetsRules
            ? `${PASSWORD_MIN_LENGTH}–${PASSWORD_MAX_LENGTH} characters met`
            : `${PASSWORD_MIN_LENGTH}–${PASSWORD_MAX_LENGTH} characters not met`}
        </span>
      </p>
      <div
        className="password-strength-bar"
        aria-hidden="true"
        data-score={estimate.score}
      >
        <span style={{ width: `${(estimate.score + 1) * 20}%` }} />
      </div>
      {estimate.suggestions.length > 0 && (
        <ul className="password-strength-tips hint" id={tipsId}>
          {estimate.suggestions.map((tip) => (
            <li key={tip}>{tip}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
