import { useState } from 'react'
import { allVlsiSearches, searchesFor } from './searches'
import Icon from './Icon'

function Row({ name, searches }) {
  return (
    <li>
      <span>{name}</span>
      {searches.map(({ site, url }) => (
        <a key={site} href={url} target="_blank" rel="noopener noreferrer">
          {site}
          <span className="hidden">
            : {name} (opens in a new tab)
          </span>
          <Icon name="external" />
        </a>
      ))}
    </li>
  )
}

export default function Elsewhere({ domains, cities, open }) {
  const [city, setCity] = useState(cities[0] ?? '')
  return (
    <details className="card elsewhere" open={open}>
      <summary>Search LinkedIn, Naukri and other job sites</summary>
      <p className="help">
        These open a ready-made search in a new tab. We can’t read or rank their jobs. We send them only the job
        title and place, not your CV or profile.
      </p>
      {cities.length > 0 && (
        <p>
          <label htmlFor="where">Where</label>
          <select id="where" value={city} onChange={(e) => setCity(e.target.value)}>
            {cities.map((c) => (
              <option key={c}>{c}</option>
            ))}
            <option value="">Anywhere in India</option>
          </select>
        </p>
      )}
      <ul>
        {domains.map((d) => (
          <Row key={d.id} name={d.name} searches={searchesFor(d.search, city)} />
        ))}
        <Row name="All VLSI jobs" searches={allVlsiSearches(city)} />
      </ul>
    </details>
  )
}
