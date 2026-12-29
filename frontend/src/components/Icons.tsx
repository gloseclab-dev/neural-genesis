const paths: Record<string, string> = {
  play: 'M8 5l11 7-11 7z', pause: 'M8 5v14M16 5v14', step: 'M5 5l10 7-10 7zM19 5v14',
  reset: 'M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5',
  settings: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2',
  activity: 'M2 12h5l3-8 4 16 3-8h5',
  target: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z',
  layers: 'M12 3l9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5',
  dna: 'M5 3c0 8 14 10 14 18M19 3C19 11 5 13 5 21M7 6h10M9 10h6M9 14h6M7 18h10',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2',
  users: 'M9 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM2 20v-2a7 7 0 0 1 14 0v2M16 5a4 4 0 0 1 0 8m2 2a6 6 0 0 1 4 6',
  leaf: 'M20 3C9 3 3 8 5 16s16 5 15-13zM3 21l12-12',
}
export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>
}
export function Logo() {
  return <svg className="logo" viewBox="0 0 48 48" fill="none" aria-hidden="true">
    <path d="M24 3 42 13v22L24 45 6 35V13z" stroke="#52ead1" strokeWidth="1.5" />
    <path d="m12 31 12-20 12 20M12 31h24M17 23h14M24 11v26" stroke="#52ead1" strokeWidth="1.4" />
    {[[24,11],[12,31],[36,31],[24,37]].map(([x,y]) => <circle key={x+','+y} cx={x} cy={y} r="2.4" fill="#b2fff0" />)}
  </svg>
}
