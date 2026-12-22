import type { SeriesDataPoint } from '@shared/api/series'
import type { ReadingDelta, Series } from '@shared/types/series'

/**
 * Au-delà, le relevé n'est plus celui de la borne. `reading_delta` prend
 * le dernier index <= from : si la collecte s'est arrêtée, cet index peut
 * dater de plusieurs jours et fin − début compte alors tout le trou, pas
 * la journée demandée. 3 h couvrent un créneau Statistics manqué (résolution
 * horaire) sans avaler une panne.
 */
export const MAX_READING_LAG_S = 3 * 3600

export function kwhCovering(delta: ReadingDelta | null, from: number, to: number): number | null {
  if (!delta || delta.kwh === null || delta.releve_debut_ts === null || delta.releve_fin_ts === null) {
    return null
  }
  if (from - delta.releve_debut_ts > MAX_READING_LAG_S) return null
  if (to - delta.releve_fin_ts > MAX_READING_LAG_S) return null
  return delta.kwh
}

/** Bilan d'un immeuble depuis minuit (heure de Zurich), lu sur les index cumulatifs.
 *
 * Deux taux, à ne pas confondre (mêmes définitions que /decompte) :
 * - autoconsommation = solaire consommé sur place / production solaire
 * - autonomie = solaire consommé sur place / consommation totale
 *   (le solaire « en direct ou via la batterie » est déjà dans la part
 *   solaire des zones : l'ajouter à part doublerait le compte)
 *
 * Le solaire sur place n'est pas le même compteur selon le site :
 * - zones Réseau (ou Grid) + Solaire (Arlopy) : somme des index « Solaire » / « Sol »
 * - pas de split par zone (Horizon, Sequoia, La Calbasse) : production − export,
 *   seulement si l'export ne dépasse pas la production
 */
export interface DayBalance {
  production: number | null
  consumption: number | null
  solarOnSite: number | null
  autoconsommation: number | null
  autonomie: number | null
  note: string | null
}

const SOLAR_ZONE = /solaire|\bsol\b/i
// « Grid » : anciens noms d'Arlopi ; « Réseau » : depuis son renommage
// (convention de La Calbasse, 2026-11).
const GRID_ZONE = /\bgrid\b|r[ée]seau/i
// « Compteur PV » : La Calbasse (51,7 kWh le 26.10.2026, comme sur place).
const PRODUCTION = /^(production\b|compteur pv \(total\)$)/i
// Horizon : la production est la somme des deux champs. Son « Compteur PV »
// ne servira que plus tard (utilisateur, 2026-11-02).
const PV_CHAMPS = /^compteur pv (ppe|garages) \(total\)$/i

/** Compteurs dont la somme est la production du bâtiment. */
export function pickProductions(series: Series[]): Series[] {
  const totals = series.filter((s) => !s.apartment && s.state_name === 'total')
  // À Sequoia, « Production Solaire » est figé. Le compteur qui avance
  // s'appelle « Solaire » (11,5 kWh le 25.09.2026). « Solaire & Batterie »
  // d'Arlopy est un calcul de Loxone, pas la production : « Compteur PV ».
  const solaire = totals.find((s) => /^solaire \(total\)$/i.test(s.label))
  if (solaire) return [solaire]
  const champs = totals.filter((s) => PV_CHAMPS.test(s.label))
  if (champs.length) return champs
  const production = totals.find((s) => PRODUCTION.test(s.label))
  return production ? [production] : []
}

export function pickExport(series: Series[]): Series | null {
  // « Compteur Intro » : compteur de raccordement de La Calbasse.
  const neg = series.find((s) => !s.apartment && s.state_name === 'totalNeg' && /r[ée]seau|alimentation|\bintro\b/i.test(s.label))
  if (neg) return neg
  return series.find((s) => !s.apartment && s.state_name === 'total' && /export/i.test(s.label)) || null
}

export function zoneSolarSeries(series: Series[]): Series[] {
  return series.filter((s) => s.apartment && s.state_name === 'total' && SOLAR_ZONE.test(s.label))
}

export function zoneGridSeries(series: Series[]): Series[] {
  return series.filter((s) => s.apartment && s.state_name === 'total' && GRID_ZONE.test(s.label))
}

/** Même compteurs, état `actual` (puissance kW) — la courbe du jour. */
export function actualsOf(all: Series[], totals: Series[]): Series[] {
  const controls = new Set(totals.map((s) => s.control_uuid))
  return all.filter((s) => s.state_name === 'actual' && controls.has(s.control_uuid))
}

export function pickImport(series: Series[]): Series | null {
  return series.find((s) =>
    !s.apartment && s.state_name === 'total' && /import|r[ée]seau/i.test(s.label) && !/export/i.test(s.label),
  ) || null
}

/** Compteurs thermiques (kWh th) : classés `energie_consommee` comme
 * l'électricité, mais à ne jamais additionner avec elle. « APPxx Chauffage »
 * de La Calbasse comptait ~150 000 kWh th par jour dans la consommation. */
function isHeat(s: Series): boolean {
  return /chaleur|ccaleur|chauffage/i.test(s.label) || /th$/i.test(s.unit || '')
}

/** Sites où « Communs » est le compteur physique parent de la PAC
 * (2026-12-22, comme `COMMUNS_PARENT_DE_PAC` côté Python) : la PAC est
 * déjà dans les Communs, elle n'est pas ajoutée une seconde fois. */
const COMMUNS_PARENT_DE_PAC = /^la calbasse$/i

/** Compteurs de consommation d'un lot, hors chaleur, buanderie et machines.
 * Plus la PAC du bâtiment quand elle a son propre compteur hors des lots
 * et hors des Communs. À Sequoia, « PAC déjà mesuré » est dans les Communs
 * et reste exclu. « Communs sans PAC » est une valeur calculée (Communs −
 * PAC) : jamais additionnée. */
export function lotConsumptionSeries(series: Series[]): Series[] {
  const pacDansCommuns = COMMUNS_PARENT_DE_PAC.test(series[0]?.miniserver || '')
  return series.filter((s) =>
    (s.apartment || (!pacDansCommuns && /^pac \(total\)$/i.test(s.label)))
    && s.state_name === 'total'
    && s.resource_type === 'energie_consommee'
    && !isHeat(s)
    && !/cenergie|nrmachine|zähler|déjà mesuré|mesuré aussi|sans pac/i.test(s.label)
    && !SOLAR_ZONE.test(s.label)
    && !GRID_ZONE.test(s.label),
  )
}

export function balanceFromKwh(
  production: number | null,
  solarOnSite: number | null,
  consumption: number | null,
): DayBalance {
  if (production === null || solarOnSite === null || consumption === null) {
    return {
      production, consumption, solarOnSite, autoconsommation: null, autonomie: null,
      note: 'Relevés incomplets depuis minuit.',
    }
  }
  if (solarOnSite < 0) {
    return {
      production, consumption, solarOnSite: null, autoconsommation: null, autonomie: null,
      note: 'L’export dépasse la production : l’autoconsommation n’est pas calculée.',
    }
  }
  if (production < 0 || consumption < 0) {
    return {
      production, consumption, solarOnSite, autoconsommation: null, autonomie: null,
      note: 'Un index a baissé : le delta depuis minuit n’est pas exploitable.',
    }
  }
  if (solarOnSite > production * 1.02 || (consumption > 0 && solarOnSite > consumption * 1.02)) {
    return {
      production, consumption, solarOnSite, autoconsommation: null, autonomie: null,
      note: 'Le solaire consommé sur place dépasse la production ou la consommation : les compteurs ne se recoupent pas.',
    }
  }
  const autoconsommation = production > 0 ? (solarOnSite / production) * 100 : null
  const autonomie = consumption > 0 ? (solarOnSite / consumption) * 100 : null
  return { production, consumption, solarOnSite, autoconsommation, autonomie, note: null }
}

/** Sequoia a des séries « Grid » / « Solaire » par lot, mais elles redistribuent
 * la production brute : le solaire sur place est production − injection. */
const POWER_BUCKET_S = 180

function bucketSum(lists: SeriesDataPoint[][]): Map<number, number> {
  const sums = new Map<number, number>()
  for (const points of lists) {
    for (const p of points) {
      if (p.value === null) continue
      const bucket = Math.floor(p.ts / POWER_BUCKET_S) * POWER_BUCKET_S
      sums.set(bucket, (sums.get(bucket) || 0) + p.value)
    }
  }
  return sums
}

/** Puissance solaire et réseau alignées sur les mêmes instants, pour une
 * aire empilée : le solaire « prend le dessus » quand sa bande dépasse
 * celle du réseau. */
/** Tous les consommateurs électriques du bâtiment : sur un site avec
 * compteurs Grid + Solaire par zone, les deux (la conso d'une zone est
 * leur somme) ; sinon les compteurs de lot. */
export function buildingConsumerSeries(series: Series[]): Series[] {
  if (usesZoneSplit(series)) return [...zoneGridSeries(series), ...zoneSolarSeries(series)]
  return lotConsumptionSeries(series)
}

export function stackPower(
  solar: SeriesDataPoint[][],
  consumption: SeriesDataPoint[][],
): { ts: number; solar: number; consumption: number }[] {
  const solarSum = bucketSum(solar)
  const consumptionSum = bucketSum(consumption)
  const times = Array.from(new Set([...solarSum.keys(), ...consumptionSum.keys()])).sort((a, b) => a - b)
  return times.map((ts) => ({
    ts,
    solar: solarSum.get(ts) || 0,
    consumption: consumptionSum.get(ts) || 0,
  }))
}

export function usesZoneSplit(series: Series[]): boolean {
  const site = series[0]?.miniserver || ''
  // Sequoia et La Calbasse : les parts réseau / solaire des lots calculées
  // par le Miniserver sont fausses (voir CLAUDE.md).
  if (/sequoia|calbasse/i.test(site)) return false
  return zoneSolarSeries(series).length > 0 && zoneGridSeries(series).length > 0
}
