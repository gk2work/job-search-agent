import { useSyncExternalStore } from 'react'

// The page is named after the #, as in #/tracker, so Back and links from emails work.
const listen = (changed) => {
  window.addEventListener('hashchange', changed)
  return () => window.removeEventListener('hashchange', changed)
}

export function useRoute() {
  const hash = useSyncExternalStore(listen, () => window.location.hash)
  const [page = '', detail = ''] = hash.replace(/^#\/?/, '').split('/')
  return [page, detail]
}

export const go = (page) => {
  window.location.hash = `/${page}`
}
