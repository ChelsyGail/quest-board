import { useState } from "react";
import {
  EMAIL_HINT,
  EMAIL_MAX_LENGTH,
  EMAIL_PATTERN,
  NAME_MAX_LENGTH,
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  formErrorsFrom,
  getCurrentUser,
  roleRequestsEnabled,
  updateUser,
} from "./api.js";
import { roleLabel } from "./format.js";
import MyRoleRequests from "./MyRoleRequests.jsx";
import PasswordStrengthMeter from "./PasswordStrengthMeter.jsx";
import { ProfileAchievements } from "./RewardsPage.jsx";

export const MISSING_NAME_HINT =
  "Confirm your first and last names below. We did not split your username automatically.";

// `profile` comes from GET /users/me. It is null when this backend has no /users/me
// yet; then only the fields the user fills in are sent.
// The name is the user's username: it is set at signup and never sent in an update.
function Profile({ session, profile, onProfileUpdated, onSessionExpired }) {
  const isLoaded = profile !== null;
  const [email, setEmail] = useState(isLoaded ? profile.email : "");
  const [firstName, setFirstName] = useState(isLoaded ? profile.firstName || "" : "");
  const [lastName, setLastName] = useState(isLoaded ? profile.lastName || "" : "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState("");
  const [refreshMessage, setRefreshMessage] = useState("");
  // Changing this makes MyRoleRequests reload the user's requests.
  const [requestsRefreshKey, setRequestsRefreshKey] = useState(0);

  const displayLabel = isLoaded
    ? profile.displayName || profile.name
    : "";
  const needsNameConfirmation =
    isLoaded && (!profile.firstName || !profile.lastName);

  // Reloads roles and access requests, e.g. after an admin reviewed a request.
  // The email input keeps an unsaved edit; if untouched, it takes the new value.
  async function handleRefresh() {
    if (isRefreshing) return;
    if (Date.now() >= Date.parse(session.expiresAt)) {
      onSessionExpired();
      return;
    }

    setIsRefreshing(true);
    setRefreshError("");
    setRefreshMessage("");
    setRequestsRefreshKey((key) => key + 1);
    let user;
    try {
      user = await getCurrentUser(session.token);
    } catch (error) {
      if (error.status === 401) {
        onSessionExpired();
        return;
      }
      setRefreshError(`Your account couldn't be refreshed. ${error.message}`);
      setIsRefreshing(false);
      return;
    }
    setEmail((current) => (current === profile.email ? user.email : current));
    setFirstName((current) =>
      current === (profile.firstName || "") ? user.firstName || "" : current
    );
    setLastName((current) =>
      current === (profile.lastName || "") ? user.lastName || "" : current
    );
    onProfileUpdated(user);
    setRefreshMessage("Your roles and details are up to date.");
    setIsRefreshing(false);
  }

  // After a save whose result is unknown, reloads the profile to see what was saved.
  async function checkWhetherSaved(changes, error) {
    const unconfirmed = `We couldn't confirm whether your changes were saved. ${error.message}`;
    if (!isLoaded) {
      setFormError(unconfirmed);
      return;
    }

    let saved;
    try {
      saved = await getCurrentUser(session.token);
    } catch (reloadError) {
      if (reloadError.status === 401) {
        onSessionExpired();
        return;
      }
      setFormError(unconfirmed);
      return;
    }

    onProfileUpdated(saved);
    const detailsSaved =
      (!changes.email || saved.email === changes.email) &&
      (!changes.first_name || saved.firstName === changes.first_name) &&
      (!changes.last_name || saved.lastName === changes.last_name);
    if (detailsSaved && !changes.password) {
      setEmail(saved.email);
      setFirstName(saved.firstName || "");
      setLastName(saved.lastName || "");
      setSuccessMessage("Changes saved.");
    } else if (detailsSaved) {
      // A password can't be read back, so its result stays unknown.
      setFormError(
        `We couldn't confirm whether your new password was saved. ${error.message} ` +
          (changes.email || changes.first_name || changes.last_name
            ? "Your other changes were saved. "
            : "") +
          "You can save it again."
      );
    } else {
      setFormError(
        `${unconfirmed} Your saved details have been reloaded above; you can save again.`
      );
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (isSubmitting) return;

    const trimmedEmail = email.trim();
    const trimmedFirst = firstName.trim();
    const trimmedLast = lastName.trim();
    const newErrors = {};
    const changes = {};

    if (trimmedFirst !== "") {
      if (trimmedFirst.length > NAME_MAX_LENGTH) {
        newErrors.firstName = `First name must be at most ${NAME_MAX_LENGTH} characters.`;
      } else if (!isLoaded || trimmedFirst !== (profile.firstName || "")) {
        changes.first_name = trimmedFirst;
      }
    } else if (isLoaded && profile.firstName) {
      newErrors.firstName = "First name cannot be empty.";
    } else if (trimmedLast !== "" || (isLoaded && !profile.firstName && trimmedLast !== "")) {
      // Allow confirming last alone only when first already stored; otherwise both needed.
      if (!isLoaded || !profile.firstName) {
        newErrors.firstName = "Please enter your first name.";
      }
    }

    if (trimmedLast !== "") {
      if (trimmedLast.length > NAME_MAX_LENGTH) {
        newErrors.lastName = `Last name must be at most ${NAME_MAX_LENGTH} characters.`;
      } else if (!isLoaded || trimmedLast !== (profile.lastName || "")) {
        changes.last_name = trimmedLast;
      }
    } else if (isLoaded && profile.lastName) {
      newErrors.lastName = "Last name cannot be empty.";
    } else if (trimmedFirst !== "" && (!isLoaded || !profile.lastName)) {
      newErrors.lastName = "Please enter your last name.";
    }

    // Only send fields that were filled in and actually changed.
    if (trimmedEmail !== "") {
      if (!EMAIL_PATTERN.test(trimmedEmail) || trimmedEmail.length > EMAIL_MAX_LENGTH) {
        newErrors.email = "Please enter a valid email address.";
      } else if (!isLoaded || trimmedEmail !== profile.email) {
        changes.email = trimmedEmail;
      }
    } else if (isLoaded) {
      newErrors.email = "Email cannot be empty.";
    }

    // An empty new password means "keep the current one". Passwords are never trimmed.
    if (newPassword !== "") {
      if (newPassword.length < PASSWORD_MIN_LENGTH) {
        newErrors.password = `Password must be at least ${PASSWORD_MIN_LENGTH} characters.`;
      } else if (newPassword.length > PASSWORD_MAX_LENGTH) {
        newErrors.password = `Password must be at most ${PASSWORD_MAX_LENGTH} characters.`;
      }
      if (confirmPassword !== newPassword) {
        newErrors.confirmPassword = "Passwords do not match.";
      }
      changes.password = newPassword;
    } else if (confirmPassword !== "") {
      newErrors.password = "Enter the new password, or clear the confirmation.";
    }

    setErrors(newErrors);
    setFormError("");
    setSuccessMessage("");
    if (Object.keys(newErrors).length > 0) return;

    if (Object.keys(changes).length === 0) {
      setFormError(
        isLoaded
          ? "You haven't changed anything yet."
          : "Enter a new email, name, or password."
      );
      return;
    }

    if (Date.now() >= Date.parse(session.expiresAt)) {
      onSessionExpired();
      return;
    }

    setIsSubmitting(true);
    let updatedUser;
    try {
      updatedUser = await updateUser(session.userId, changes, session.token);
    } catch (error) {
      if (error.status === 401) {
        onSessionExpired();
        return;
      }
      if (error.resultUnknown) {
        await checkWhetherSaved(changes, error);
      } else {
        const mapped = formErrorsFrom(error, [
          "email",
          "password",
          "first_name",
          "last_name",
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
      }
      setIsSubmitting(false);
      return;
    }

    if (isLoaded) {
      onProfileUpdated(updatedUser);
      setEmail(updatedUser.email);
      setFirstName(updatedUser.firstName || "");
      setLastName(updatedUser.lastName || "");
    } else {
      setEmail("");
      setFirstName("");
      setLastName("");
    }
    setNewPassword("");
    setConfirmPassword("");
    setSuccessMessage(
      changes.password ? "Changes saved, including your new password." : "Changes saved."
    );
    setIsSubmitting(false);
  }

  return (
    <div className="page-stack">
      <header className="page-header">
        <h2 className="screen-title">Your account</h2>
      </header>

      <ProfileAchievements session={session} onSessionExpired={onSessionExpired} />

      {isLoaded ? (
        <>
          <div className="account-summary">
            <p>
              Signed in as <strong>{displayLabel}</strong>
              <br />
              {profile.email}
              <br />
              <span className="muted">
                Roles:{" "}
                {profile.roles.length > 0 ? profile.roles.map(roleLabel).join(", ") : "none"}
              </span>
            </p>
            <button
              type="button"
              className="button button-secondary button-small"
              onClick={handleRefresh}
              disabled={isRefreshing}
            >
              {isRefreshing ? "Refreshing…" : "Refresh"}
            </button>
          </div>
          <p className="form-error refresh-status" role="alert">{refreshError}</p>
          <p className="message refresh-status" aria-live="polite">{refreshMessage}</p>
        </>
      ) : (
        <p className="notice">
          Your current details can&apos;t be loaded, because the server doesn&apos;t support it yet.
          You can still update them: fill in only the fields you want to change.
        </p>
      )}

      <form onSubmit={handleSubmit} noValidate className="profile-form panel">
        <div className="form-grid">
          {isLoaded && (
            <div className="field">
              <label htmlFor="name">Username</label>
              <input
                type="text"
                id="name"
                value={profile.name}
                readOnly
                aria-describedby="name-hint"
                className="read-only"
              />
              <p className="hint" id="name-hint">
                Your username can&apos;t be changed.
              </p>
            </div>
          )}

          <div className="field">
            <label htmlFor="first-name">First name</label>
            <input
              type="text"
              id="first-name"
              autoComplete="given-name"
              value={firstName}
              onChange={(event) => setFirstName(event.target.value)}
              className={errors.firstName ? "invalid" : ""}
              aria-describedby={needsNameConfirmation ? "name-parts-hint" : undefined}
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
              aria-describedby={needsNameConfirmation ? "name-parts-hint" : undefined}
            />
            {needsNameConfirmation && (
              <p className="hint" id="name-parts-hint">
                {MISSING_NAME_HINT}
              </p>
            )}
            <p className="error">{errors.lastName}</p>
          </div>

          <div className="field">
            <label htmlFor="email">{isLoaded ? "Email" : "New email"}</label>
            <input
              type="email"
              id="email"
              autoComplete="email"
              aria-describedby="email-hint"
              placeholder={isLoaded ? "" : "Leave empty to keep your current email"}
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
            <label htmlFor="new-password">New password</label>
            <input
              type="password"
              id="new-password"
              autoComplete="new-password"
              aria-describedby="new-password-hint password-strength"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              className={errors.password ? "invalid" : ""}
            />
            <p className="hint" id="new-password-hint">
              Leave empty to keep your current password. {PASSWORD_MIN_LENGTH}–
              {PASSWORD_MAX_LENGTH} characters required. Strength is an estimate and is
              separate from that rule.
            </p>
            <PasswordStrengthMeter password={newPassword} />
            <p className="error">{errors.password}</p>
          </div>

          <div className="field">
            <label htmlFor="confirm-new-password">Confirm new password</label>
            <input
              type="password"
              id="confirm-new-password"
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              className={errors.confirmPassword ? "invalid" : ""}
            />
            <p className="error">{errors.confirmPassword}</p>
          </div>
        </div>

        <div className="form-actions">
          <button type="submit" className="button button-inline" disabled={isSubmitting}>
            {isSubmitting ? "Saving…" : "Save changes"}
          </button>
        </div>

        <p className="form-error form-error-left" role="alert">
          {formError}
        </p>
        <p className="message message-left" aria-live="polite">
          {successMessage}
        </p>
      </form>

      {isLoaded && roleRequestsEnabled() && (
        <MyRoleRequests
          session={session}
          currentRoles={profile.roles}
          refreshKey={requestsRefreshKey}
          onSessionExpired={onSessionExpired}
        />
      )}
    </div>
  );
}

export default Profile;
