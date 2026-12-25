export const MIN_PASSWORD_LENGTH = 10;

export interface PasswordAssessment {
  ok: boolean;
  score: 0 | 1 | 2 | 3;
  message: string;
}

const COMMON = ["password", "12345678", "qwerty", "letmein", "iloveyou", "admin", "welcome", "wallet", "metamask", "bitcoin", "ethereum"];

/** Local, offline strength check for the vault password. */
export function assessPassword(password: string): PasswordAssessment {
  if (password.length < MIN_PASSWORD_LENGTH) {
    return { ok: false, score: 0, message: `Use at least ${MIN_PASSWORD_LENGTH} characters.` };
  }
  const lower = password.toLowerCase();
  if (COMMON.some((word) => lower.includes(word))) {
    return { ok: false, score: 0, message: "Avoid common words such as “password” or “wallet”." };
  }
  if (new Set(password).size < 5 || /^(.)\1+$/.test(password) || /^(0123456789|1234567890|abcdefghij)/.test(lower)) {
    return { ok: false, score: 0, message: "This password is too repetitive or predictable." };
  }
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^a-zA-Z0-9]/].filter((pattern) => pattern.test(password)).length;
  if (password.length >= 16 && classes >= 3) return { ok: true, score: 3, message: "Strong password." };
  if (password.length >= 12 && classes >= 2) return { ok: true, score: 2, message: "Good password. A longer passphrase is stronger." };
  return { ok: true, score: 1, message: "Acceptable, but a longer passphrase would be much harder to guess." };
}
