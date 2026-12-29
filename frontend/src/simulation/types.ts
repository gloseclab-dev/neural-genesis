export interface Config {
  width: number; height: number; initial_population: number; max_population: number
  max_resources: number; mutation_rate: number; seed: number; provider: 'native' | 'mock'
}
export interface Organism {
  id: number; x: number; y: number; energy: number; generation: number; heading: number
  visual: number[]
}
export interface Stats {
  population: number; resources: number; births: number; deaths: number
  max_generation: number; mean_energy: number; mean_generation: number
  cohorts: { generation: number; organism_seconds: number; energy_per_second: number; births_per_second: number }[]
}
export interface Snapshot {
  tick: number; time: number; running: boolean; speed: number; config: Config
  stats: Stats; resources: [number, number][]; organisms: Organism[]
}
export interface Inspection {
  id: number; parent: number | null; generation: number; age: number; energy: number
  genome: Record<string, number>; weights: number[]
  birth_tick: number | null; offspring: number[]
  neural: { inputs: number[]; hidden: number[]; outputs: number[]; applied_outputs: number[] } | null
}
export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api/' + path, {
    method, headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) throw new Error('Request failed (' + response.status + ')')
  return response.json() as Promise<T>
}
