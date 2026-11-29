// Local password strength estimation (zxcvbn). Never sends passwords anywhere.
import { Options, ZxcvbnFactory } from "@zxcvbn-ts/core";
import * as zxcvbnCommonPackage from "@zxcvbn-ts/language-common";

let zxcvbn = null;

function getEstimator() {
  if (zxcvbn) return zxcvbn;
  const options = new Options({
    graphs: zxcvbnCommonPackage.adjacencyGraphs,
    dictionary: {
      ...zxcvbnCommonPackage.dictionary,
    },
  });
  zxcvbn = new ZxcvbnFactory(options);
  return zxcvbn;
}

const LABELS = ["Very weak", "Weak", "Fair", "Strong", "Very strong"];

/**
 * @param {string} password
 * @returns {{ score: number, label: string, suggestions: string[], meetsLength: boolean, meetsRules: boolean }}
 */
export function estimatePasswordStrength(password, { minLength = 12, maxLength = 128 } = {}) {
  const meetsLength = password.length >= minLength && password.length <= maxLength;
  if (!password) {
    return {
      score: 0,
      label: "",
      suggestions: [],
      meetsLength: false,
      meetsRules: false,
    };
  }
  const result = getEstimator().check(password);
  const score = Math.max(0, Math.min(4, result.score ?? 0));
  const feedback = result.feedback || {};
  const suggestions = [];
  if (feedback.warning) suggestions.push(feedback.warning);
  for (const tip of feedback.suggestions || []) {
    if (tip && !suggestions.includes(tip)) suggestions.push(tip);
  }
  if (!meetsLength && password.length < minLength) {
    suggestions.unshift(`Use at least ${minLength} characters.`);
  } else if (!meetsLength && password.length > maxLength) {
    suggestions.unshift(`Use at most ${maxLength} characters.`);
  }
  return {
    score,
    label: LABELS[score],
    suggestions: suggestions.slice(0, 3),
    meetsLength,
    meetsRules: meetsLength,
  };
}
