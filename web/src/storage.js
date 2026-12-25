// Without an account, the confirmed profile stays in this browser and the server keeps nothing.
// After signing in it moves to the account, and this copy is removed.
const KEY = 'vlsi-profile-v1'

export function loadProfile() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY))
    const ok = Array.isArray(saved?.domains) && Array.isArray(saved.cities) && Array.isArray(saved.skills)
    return ok && typeof saved.years === 'number' ? saved : null
  } catch {
    return null
  }
}

export function saveProfile(profile) {
  try {
    localStorage.setItem(KEY, JSON.stringify(profile))
  } catch {
    // Private windows can refuse storage; the profile then lasts until the tab closes.
  }
}

export function deleteProfile() {
  try {
    localStorage.removeItem(KEY)
  } catch {
    // Nothing was stored.
  }
}

export function sameProfile(a, b) {
  const text = (p) =>
    JSON.stringify([p.years, ...[p.domains, p.cities, p.skills].map((list) => [...list].sort())])
  return text(a) === text(b)
}
