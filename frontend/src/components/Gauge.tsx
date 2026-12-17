interface Props {
  label: string;
  value: number;
  warn: number;
  crit: number;
  compact?: boolean;
}

/** Yatay gösterge çubuğu. Eşiklerin altına düşünce rengi değişir. */
export function Gauge({ label, value, warn, crit, compact }: Props) {
  const tone = value < crit ? "crit" : value < warn ? "warn" : "ok";
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className={`gauge gauge--${tone}${compact ? " gauge--compact" : ""}`}>
      <span className="gauge__label">{label}</span>
      <span className="gauge__value">%{Math.round(v)}</span>
      <span
        className="gauge__track"
        role="meter"
        aria-label={label}
        aria-valuenow={Math.round(v)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span className="gauge__fill" style={{ width: `${v}%` }} />
        <span className="gauge__tick" style={{ left: `${crit}%` }} />
      </span>
    </div>
  );
}
