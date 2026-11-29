import { useState } from "react";
import {
  EMAIL_HINT,
  EMAIL_MAX_LENGTH,
  EMAIL_PATTERN,
  EMAIL_PLACEHOLDER,
  NAME_MAX_LENGTH,
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  REASON_MAX_LENGTH,
  REQUESTABLE_ROLES,
  createRoleRequest,
  formErrorsFrom,
  listMyRoleRequests,
  login,
  registerUser,
  roleRequestsEnabled,
} from "./api.js";
import { roleLabel } from "./format.js";
import PasswordStrengthMeter from "./PasswordStrengthMeter.jsx";

function validate(name, firstName, lastName, email, password, confirmPassword, reason) {
  const errors = {};

  if (name.trim() === "") {
    errors.name = "Please enter a username.";
  } else if (name.trim().length > NAME_MAX_LENGTH) {
    errors.name = `Username must be at most ${NAME_MAX_LENGTH} characters.`;
  }

  if (firstName.trim() === "") {
    errors.firstName = "Please enter your first name.";
  } else if (firstName.trim().length > NAME_MAX_LENGTH) {
    errors.firstName = `First name must be at most ${NAME_MAX_LENGTH} characters.`;
  }

  if (lastName.trim() === "") {
    errors.lastName = "Please enter your last name.";
  } else if (lastName.trim().length > NAME_MAX_LENGTH) {
    errors.lastName = `Last name must be at most ${NAME_MAX_LENGTH} characters.`;
  }

  if (email.trim() === "") {
    errors.email = "Please enter your email.";
  } else if (!EMAIL_PATTERN.test(email.trim()) || email.trim().length > EMAIL_MAX_LENGTH) {
    errors.email = "Please enter a valid email address.";
  }

  // Passwords are never trimmed: spaces are valid password characters.
  if (password.length < PASSWORD_MIN_LENGTH) {
    errors.password = `Password must be at least ${PASSWORD_MIN_LENGTH} characters.`;
  } else if (password.length > PASSWORD_MAX_LENGTH) {
    errors.password = `Password must be at most ${PASSWORD_MAX_LENGTH} characters.`;
  }

  if (confirmPassword === "") {
    errors.confirmPassword = "Please confirm your password.";
  } else if (confirmPassword !== password) {
    errors.confirmPassword = "Passwords do not match.";
  }

  if (reason.length > REASON_MAX_LENGTH) {
    errors.reason = `Reason must be at most ${REASON_MAX_LENGTH} characters.`;
  }

  return errors;
}

// Sends one approval request per selected role and describes what actually happened.
// When a request's result is unknown, the user's requests are reloaded to find out.
async function sendRoleRequests(roles, reason, token) {
  const results = [];
  for (const role of roles) {
    try {
      await createRoleRequest(role, reason, token);
      results.push({ role, outcome: "sent" });
    } catch (error) {
      const why = error.isUnsupported
        ? "the server doesn't accept access requests yet."
        : error.message;
      results.push({ role, outcome: error.resultUnknown ? "unknown" : "failed", why });
    }
  }

  if (results.some((result) => result.outcome === "unknown")) {
    try {
      const saved = await listMyRoleRequests(token);
      for (const result of results.filter((item) => item.outcome === "unknown")) {
        const received = saved.some(
          (request) => request.role === result.role && request.status === "pending"
        );
        Object.assign(
          result,
          received ? { outcome: "sent" } : { outcome: "failed", why: "the server didn't receive it." }
        );
      }
    } catch {
      // The results stay unknown.
    }
  }

  const messages = results.map(({ role, outcome, why }) => {
    if (outcome === "sent") {
      return `Your ${roleLabel(role)} access request was sent and is waiting for approval.`;
    }
    if (outcome === "unknown") {
      return `We couldn't confirm whether your ${roleLabel(role)} access request was sent: ${why}`;
    }
    return `Your ${roleLabel(role)} access request was not sent: ${why}`;
  });
  if (results.some((result) => result.outcome === "unknown")) {
    messages.push("Your account page shows which requests arrived.");
  } else if (results.some((result) => result.outcome === "failed")) {
    messages.push("You can request access again from your account page.");
  }
  return messages.join(" ");
}

function Signup({ onAuthenticated, onAccountCreated, onBackToLogin }) {
  const [name, setName] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [requestedRoles, setRequestedRoles] = useState([]);
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const canRequestRoles = roleRequestsEnabled();

  function toggleRole(role) {
    setRequestedRoles((roles) =>
      roles.includes(role) ? roles.filter((r) => r !== role) : [...roles, role]
    );
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (isSubmitting) return;

    const roles = canRequestRoles ? requestedRoles : [];
    const roleReason = roles.length > 0 ? reason.trim() : "";

    const newErrors = validate(
      name,
      firstName,
      lastName,
      email,
      password,
      confirmPassword,
      roleReason
    );
    setErrors(newErrors);
    setFormError("");
    if (Object.keys(newErrors).length > 0) return;

    setIsSubmitting(true);

    let accountEmail = email.trim();
    let session = null;
    const username = name.trim();
    const given = firstName.trim();
    const family = lastName.trim();
    try {
      const user = await registerUser(username, accountEmail, password, {
        firstName: given,
        lastName: family,
      });
      accountEmail = user.email;
    } catch (error) {
      if (!error.resultUnknown) {
        const mapped = formErrorsFrom(error, [
          "name",
          "first_name",
          "last_name",
          "email",
          "password",
        ]);
        const fieldErrors = { ...mapped.fieldErrors };
        if (fieldErrors.first_name) {
          fieldErrors.firstName = fieldErrors.first_name;
          delete fieldErrors.first_name;
        }
        if (fieldErrors.last_name) {
          fieldErrors.lastName = fieldErrors.last_name;
          delete fieldErrors.last_name;
        }
        setErrors(fieldErrors);
        setFormError(mapped.formError);
        setIsSubmitting(false);
        return;
      }
      // The account may have been created before the connection failed. Logging in
      // with the same details shows whether it exists.
      try {
        session = await login(accountEmail, password);
      } catch (loginError) {
        setFormError(
          loginError.status === 401
            ? `We couldn't confirm whether your account was created. ${error.message} ` +
                "Logging in with these details didn't work either, so you can try again."
            : `We couldn't confirm whether your account was created. ${error.message} ` +
                "Try logging in with this email and password before signing up again."
        );
        setIsSubmitting(false);
        return;
      }
    }

    // The account exists now. Log in right away so the user lands on their account screen.
    if (!session) {
      try {
        session = await login(accountEmail, password);
      } catch {
        onAccountCreated(
          accountEmail,
          roles.length > 0
            ? "Your access request was not sent, because you couldn't be logged in " +
                "automatically. After logging in, you can request access from your account page."
            : ""
        );
        return;
      }
    }

    // Role requests need a logged-in user, so they can only be sent after signing in.
    let message = "Your account was created.";
    if (roles.length > 0) {
      message += " " + (await sendRoleRequests(roles, roleReason, session.token));
    }
    onAuthenticated(session, message);
  }

  const roleHint = canRequestRoles
    ? "Every new account is a student account. Organizer and moderator access must be " +
      "approved by a QuestBoard admin; your request is sent after your account is created."
    : "Requesting organizer or moderator access isn't available yet. " +
      "Every new account is a student account.";

  return (
    <>
      <h2 className="screen-title">Create your account</h2>

      <form onSubmit={handleSubmit} noValidate>
        <div className="field">
          <label htmlFor="name">Username</label>
          <input
            type="text"
            id="name"
            autoComplete="username"
            aria-describedby="name-hint"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className={errors.name ? "invalid" : ""}
          />
          <p className="hint" id="name-hint">
            This is your QuestBoard username. It can&apos;t be changed later.
          </p>
          <p className="error">{errors.name}</p>
        </div>

        <div className="field">
          <label htmlFor="first-name">First name</label>
          <input
            type="text"
            id="first-name"
            autoComplete="given-name"
            value={firstName}
            onChange={(event) => setFirstName(event.target.value)}
            className={errors.firstName ? "invalid" : ""}
          />
          <p className="error">{errors.firstName}</p>
        </div>

        <div className="field">
          <label htmlFor="last-name">Last name</label>
          <input
            type="text"
            id="last-name"
            autoComplete="family-name"
            value={lastName}
            onChange={(event) => setLastName(event.target.value)}
            className={errors.lastName ? "invalid" : ""}
          />
          <p className="error">{errors.lastName}</p>
        </div>

        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            type="email"
            id="email"
            placeholder={EMAIL_PLACEHOLDER}
            autoComplete="email"
            aria-describedby="email-hint"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={errors.email ? "invalid" : ""}
          />
          <p className="hint" id="email-hint">
            {EMAIL_HINT}
          </p>
          <p className="error">{errors.email}</p>
        </div>

        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            type="password"
            id="password"
            autoComplete="new-password"
            aria-describedby="password-hint password-strength"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className={errors.password ? "invalid" : ""}
          />
          <p className="hint" id="password-hint">
            {PASSWORD_MIN_LENGTH}–{PASSWORD_MAX_LENGTH} characters required. Strength is an
            estimate and is separate from that rule.
          </p>
          <PasswordStrengthMeter password={password} />
          <p className="error">{errors.password}</p>
        </div>

        <div className="field">
          <label htmlFor="confirm-password">Confirm password</label>
          <input
            type="password"
            id="confirm-password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
            className={errors.confirmPassword ? "invalid" : ""}
          />
          <p className="error">{errors.confirmPassword}</p>
        </div>

        <fieldset className="role-requests" disabled={!canRequestRoles}>
          <legend>Request extra access (optional)</legend>
          <p className="hint" id="role-hint">{roleHint}</p>
          {REQUESTABLE_ROLES.map((role) => (
            <label className="checkbox" key={role}>
              <input
                type="checkbox"
                aria-describedby="role-hint"
                checked={requestedRoles.includes(role)}
                onChange={() => toggleRole(role)}
              />
              Request {roleLabel(role)} access (requires approval)
            </label>
          ))}

          {canRequestRoles && requestedRoles.length > 0 && (
            <div className="field reason">
              <label htmlFor="reason">Why do you need this access? (optional)</label>
              <textarea
                id="reason"
                rows="3"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                className={errors.reason ? "invalid" : ""}
              />
              <p className="error">{errors.reason}</p>
            </div>
          )}
        </fieldset>

        <button type="submit" className="button" disabled={isSubmitting}>
          {isSubmitting ? "Creating account…" : "Sign up"}
        </button>

        <p className="form-error" role="alert">{formError}</p>
      </form>

      <p className="signup">
        Already have an account?{" "}
        <button
          type="button"
          className="link-button"
          onClick={onBackToLogin}
          disabled={isSubmitting}
        >
          Back to login
        </button>
      </p>
    </>
  );
}

export default Signup;
