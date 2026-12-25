import { useState } from 'react'
import Problem from './Problem'
import { useAction } from './useAction'

const MAX_DOMAINS = 5
const SECTIONS = {
  header: 'From the top of your CV',
  summary: 'From your summary',
  work: 'From your work experience',
  internship: 'From your internship',
  projects: 'From your projects',
  skills: 'From your skills list',
  education: 'From your education',
  training: 'From your training',
  other: 'From elsewhere in your CV',
}

function start(draft, saved) {
  if (saved) return { ...saved, years: String(saved.years) }
  return {
    domains: draft?.status === 'classified' ? draft.domains.map((d) => d.id) : [],
    years: draft?.years == null ? '' : String(draft.years),
    cities: [],
    skills: draft?.skills.map((s) => s.name) ?? [],
  }
}

const toggle = (list, item) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item])

function Intro({ draft }) {
  if (!draft) return <p className="lead">Choose what you do and where you’d like to work.</p>
  if (draft.status === 'not_vlsi')
    return (
      <p className="message warn">
        We couldn’t find chip design work in this CV. If that’s wrong, choose your domain below. This site
        only lists VLSI jobs.
      </p>
    )
  if (draft.status === 'unclear')
    return (
      <p className="message warn">
        Your CV points to more than one domain about equally. Choose the ones you want jobs in.
      </p>
    )
  return <p className="lead">This is what we read from your CV. Correct anything that’s wrong.</p>
}

export default function Confirm({ options, draft, saved, onConfirm, onBack }) {
  const [form, setForm] = useState(() => start(draft, saved))
  const [tried, setTried] = useState(false)
  const { busy, error, run } = useAction()
  const set = (change) => setForm((f) => ({ ...f, ...change }))

  const suggested = draft?.domains ?? []
  const groups = {}
  for (const d of options.domains) (groups[d.group] ??= []).push(d)

  const years = Number(form.years)
  const badYears = form.years.trim() === '' || !(years >= 0 && years <= 45)
  const noDomain = form.domains.length === 0
  const full = form.domains.length >= MAX_DOMAINS
  const allSkills = Object.values(options.skills).flat()

  function submit(e) {
    e.preventDefault()
    setTried(true)
    if (noDomain) document.getElementById('domains').focus()
    else if (badYears) document.getElementById('years').focus()
    else run(() => onConfirm({ ...form, years }))
  }

  return (
    <form className="medium" onSubmit={submit} noValidate>
      <h1 tabIndex={-1}>Check your profile</h1>
      <Intro draft={draft} />

      <fieldset className="card" id="domains" tabIndex={-1} aria-describedby="domains-help">
        <legend>Your domains</legend>
        <p id="domains-help" className={tried && noDomain ? 'help bad' : 'help'}>
          {tried && noDomain ? 'Choose at least one domain.' : `Choose up to ${MAX_DOMAINS}.`}
        </p>

        {suggested.length > 0 && (
          <ul className="found">
            {suggested.map((d) => (
              <li key={d.id}>
                <h2>
                  {d.name} <span className="share">{d.weight}% of the evidence</span>
                </h2>
                {d.evidence.map((e) => (
                  <blockquote key={e.quote}>
                    {e.quote}
                    <cite>{SECTIONS[e.section]}</cite>
                  </blockquote>
                ))}
              </li>
            ))}
          </ul>
        )}

        <div className="layers">
          {Object.entries(groups).map(([group, domains], i) => (
            <div key={group} className={`layer layer-${i}`} role="group" aria-label={group}>
              <h3>{group}</h3>
              {domains.map((d) => {
                const on = form.domains.includes(d.id)
                return (
                  <label key={d.id}>
                    <input
                      type="checkbox"
                      checked={on}
                      disabled={!on && full}
                      onChange={() => set({ domains: toggle(form.domains, d.id) })}
                    />
                    <span className="swatch" aria-hidden="true" />
                    {d.name}
                  </label>
                )
              })}
            </div>
          ))}
        </div>
      </fieldset>

      <fieldset className="card">
        <legend>Experience</legend>
        <label htmlFor="years">Years of chip design work</label>
        <input
          id="years"
          type="number"
          inputMode="decimal"
          min="0"
          max="45"
          step="0.1"
          value={form.years}
          onChange={(e) => set({ years: e.target.value })}
          aria-invalid={tried && badYears}
          aria-describedby="years-help"
        />
        <p id="years-help" className={tried && badYears ? 'help bad' : 'help'}>
          {tried && badYears
            ? 'Enter a number from 0 to 45.'
            : 'Leave out internships and jobs outside chip design. Enter 0 if you’re a fresher.'}
        </p>
        {draft?.years_basis.length > 0 && (
          <p className="help">Counted from: {draft.years_basis.join(' • ')}</p>
        )}
        {draft?.notes.map((note) => (
          <p key={note} className="message warn">
            {note}
          </p>
        ))}
      </fieldset>

      <fieldset className="card">
        <legend>Where you’d like to work</legend>
        <p className="help">
          Leave all of these off to see jobs anywhere in India.
          {draft?.cities[0] && ` Your CV mentions ${draft.cities[0]}.`}
        </p>
        <div className="chips">
          {options.cities.map((city) => (
            <button
              type="button"
              key={city}
              aria-pressed={form.cities.includes(city)}
              onClick={() => set({ cities: toggle(form.cities, city) })}
            >
              {city}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="card">
        <legend>Skills</legend>
        <p className="help">
          Jobs that ask for these are listed higher. Select a skill to remove it.
        </p>
        <div className="chips">
          {form.skills.map((skill) => (
            <button
              type="button"
              key={skill}
              aria-label={`Remove ${skill}`}
              aria-pressed="true"
              onClick={() => set({ skills: toggle(form.skills, skill) })}
            >
              {skill} <span aria-hidden="true">×</span>
            </button>
          ))}
        </div>
        <label htmlFor="add-skill">Add a skill</label>
        <select
          id="add-skill"
          value=""
          onChange={(e) => set({ skills: [...form.skills, e.target.value] })}
          disabled={form.skills.length === allSkills.length}
        >
          <option value="" disabled>
            Choose…
          </option>
          {Object.entries(options.skills).map(([group, names]) => (
            <optgroup key={group} label={group}>
              {names
                .filter((n) => !form.skills.includes(n))
                .map((n) => (
                  <option key={n}>{n}</option>
                ))}
            </optgroup>
          ))}
        </select>
      </fieldset>

      <Problem>{error}</Problem>
      <div className="actions sticky">
        <button className="primary" type="submit" disabled={busy}>
          Show jobs
        </button>
        <button className="link" type="button" onClick={onBack}>
          Upload a different CV
        </button>
      </div>
    </form>
  )
}
