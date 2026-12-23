export interface RiskStyle {
  label: string;
  color: string;
}

/** Index = risk level sent by the API (0 Low ... 4 No Travel). */
export const RISK_LEVELS: RiskStyle[] = [
  { label: "Low", color: "#2f9e5b" },
  { label: "Moderate", color: "#e0a800" },
  { label: "High", color: "#f07c00" },
  { label: "Severe", color: "#e03131" },
  { label: "No Travel", color: "#7b2cbf" },
];

export const UNKNOWN_RISK: RiskStyle = { label: "No forecast", color: "#868e96" };

export function riskStyle(level: number | null | undefined): RiskStyle {
  return level == null ? UNKNOWN_RISK : (RISK_LEVELS[level] ?? UNKNOWN_RISK);
}
