import { useEffect, useRef, useState } from 'react'
import Answers from './Answers'
import { changeTracked, getHelp, matchCv, trackJob } from './api'
import Icon from './Icon'
import { Monogram } from './JobParts'
import { writeLetter } from './letter'
import Problem from './Problem'
import { loadAnswers } from './storage'
import { useAction } from './useAction'

const PRESELECTED = 3

function Skills({ title, help, items, kind }) {
  if (items.length === 0) return null
  return (
    <div className={`asks ${kind}`}>
      <h3>{title}</h3>
      {help && <p className="help">{help}</p>}
      <ul>
        {items.map((s) => (
          <li key={s.skill}>
            <strong>{s.skill}</strong>
            {s.knows && <> (you know {s.knows})</>}
            {s.line && <blockquote>{s.line}</blockquote>}
          </li>
        ))}
      </ul>
    </div>
  )
}

function CvMatch({ job, id, cv, chosen, onRead, onChoose }) {
  const { busy, error, run } = useAction()
  const input = useRef(null)
  const unnamed = cv ? job.has.filter((s) => !cv.named.includes(s.skill)) : []
  const unlisted = cv ? job.missing.filter((s) => cv.named.includes(s.skill)) : []

  return (
    <>
      <p className="help">
        Choose the CV you plan to send. We find your own lines that answer this advert, then forget the file.
      </p>
      <input
        ref={input}
        id="job-cv"
        type="file"
        accept=".pdf,.docx"
        className="hidden"
        tabIndex={-1}
        aria-label="CV file"
        onChange={(e) => {
          const file = e.target.files[0]
          e.target.value = ''
          if (file) run(async () => onRead(await matchCv(id, file)))
        }}
      />
      <button disabled={busy} onClick={() => input.current.click()}>
        {busy ? 'Reading your CV…' : cv ? 'Choose another CV' : 'Choose your CV'}
      </button>
      <Problem>{error}</Problem>
      {cv && (
        <div role="status">
          {cv.lines.length > 0 ? (
            <>
              <h3>Your lines that fit best</h3>
              <p className="help">Ticked lines go into the letter. Consider moving them up in your CV too.</p>
            </>
          ) : (
            <p className="message warn">
              No line about your work or projects uses the words in this advert. If you have done this work, say so
              in your CV.
            </p>
          )}
        </div>
      )}
      {cv?.lines.map((line) => (
        <label key={line.text} className="choice top">
          <input
            type="checkbox"
            checked={chosen.includes(line.text)}
            onChange={() =>
              onChoose(
                cv.lines
                  .map((l) => l.text)
                  .filter((t) => (t === line.text ? !chosen.includes(t) : chosen.includes(t))),
              )
            }
          />
          <span>{line.text}</span>
        </label>
      ))}
      {unnamed.length > 0 && (
        <p className="message warn">
          In your profile but not in this CV: {unnamed.map((s) => s.skill).join(', ')}. The advert asks for{' '}
          {unnamed.length === 1 ? 'it' : 'them'}, so add {unnamed.length === 1 ? 'it' : 'them'} if you have done
          the work.
        </p>
      )}
      {unlisted.length > 0 && (
        <p className="message warn">
          In this CV but not in your profile: {unlisted.map((s) => s.skill).join(', ')}.{' '}
          <a href="#/profile">Update your profile</a> to get better matches.
        </p>
      )}
    </>
  )
}

export default function Apply({ id, options, profile, user, guard }) {
  const [job, setJob] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [cv, setCv] = useState(null)
  const [chosen, setChosen] = useState([])
  const [edited, setEdited] = useState(null) // the person's own version of the letter
  const [answers, setAnswers] = useState(() => loadAnswers() ?? {})
  const [copied, setCopied] = useState('')
  const [applied, setApplied] = useState(false)
  const apply = useAction()

  useEffect(() => {
    let current = true
    getHelp(id, profile).then(
      (found) => current && setJob(found),
      (e) => current && setLoadError(e.message),
    )
    return () => {
      current = false
    }
  }, [id, profile])

  if (!job)
    return (
      <section>
        <h1 tabIndex={-1}>Prepare your application</h1>
        <Problem>{loadError}</Problem>
      </section>
    )

  const nameOf = (domain) => options.domains.find((d) => d.id === domain)?.name ?? domain
  const domains = (profile.domains.includes(job.domain) ? [job.domain] : profile.domains).map(nameOf)
  const draft = writeLetter({ name: answers.name ?? '', job, years: profile.years, domains, lines: chosen })
  const letter = edited ?? draft

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text)
      setCopied('Copied.')
    } catch {
      setCopied('Your browser did not allow copying. Select the text and copy it yourself.')
    }
  }

  const markApplied = () =>
    apply.run(async () => {
      const entry = await guard(trackJob({ job: Number(id) }))
      // Never moves an application back from a later stage.
      if (entry.status === 'saved') await guard(changeTracked(entry.id, { status: 'applied' }))
      setApplied(true)
    })

  function download() {
    const url = URL.createObjectURL(new Blob([letter], { type: 'text/plain' }))
    const link = Object.assign(document.createElement('a'), { href: url, download: 'cover-letter.txt' })
    link.click()
    URL.revokeObjectURL(url)
  }

  const official = job.url && !job.closed && (
    <a className="button primary" href={job.url} target="_blank" rel="noopener noreferrer">
      Open {job.company}’s page
      <Icon name="external" />
    </a>
  )

  return (
    <section>
      <a className="back" href="#/jobs">
        Back to your matches
      </a>
      <h1 tabIndex={-1}>Prepare your application</h1>
      <div className="split">
        <aside className="card summary">
          <div className="job-head">
            <Monogram company={job.company} />
            <div className="job-title">
              <h2>{job.title}</h2>
              <p className="facts">
                <strong>{job.company}</strong>
                {job.cities.length > 0 && <span>{job.cities.join(', ')}</span>}
              </p>
            </div>
          </div>
          <p>{job.experience}.</p>
          {job.closed && <p className="message warn">This job is no longer advertised.</p>}
          {official}
          {user &&
            (applied ? (
              <p role="status">
                Marked as applied in <a href="#/tracker">your tracker</a>.
              </p>
            ) : (
              <button disabled={apply.busy} onClick={markApplied}>
                <Icon name="check" />
                I’ve applied
              </button>
            ))}
          <Problem>{apply.error}</Problem>
          <p className="help">You apply on their own page. We never submit anything for you.</p>
        </aside>
        <div>
          <section className="card part">
            <h2>What they ask for</h2>
            <Skills kind="has" title="You have" items={job.has} />
            <Skills kind="similar" title="You know something similar" items={job.similar} />
            <Skills
              kind="missing"
              title="Not in your profile"
              help="Don’t claim these. Expect a question about them, and say how you would learn."
              items={job.missing}
            />
            {job.has.length + job.similar.length + job.missing.length === 0 && (
              <p className="help">This advert doesn’t name any tool or skill we know. Read it in full on their page.</p>
            )}
          </section>

          <section className="card part">
            <h2>Match your CV to it</h2>
            <CvMatch
              job={job}
              id={id}
              cv={cv}
              chosen={chosen}
              onChoose={setChosen}
              onRead={(found) => {
                setCv(found)
                setChosen(found.lines.slice(0, PRESELECTED).map((l) => l.text))
              }}
            />
          </section>

          <section className="card part">
            <h2>Cover letter</h2>
            <p className="help">
              A plain first draft from your profile and the lines you ticked. Check every word, and add a sentence on why
              you want to work at {job.company}: only you can write that. The letter isn’t saved, so copy or download it.
            </p>
            <label htmlFor="letter" className="over">
              Your letter
            </label>
            <textarea id="letter" rows={16} value={letter} onChange={(e) => setEdited(e.target.value)} />
            <div className="row">
              <button onClick={() => copy(letter)}>Copy letter</button>
              <button onClick={download}>Download</button>
              {edited !== null && edited !== draft && (
                <button className="link" onClick={() => setEdited(null)}>
                  Discard my changes and use the latest draft
                </button>
              )}
            </div>
          </section>

          <section className="card part">
            <h2>Your usual answers</h2>
            <Answers answers={answers} onChange={setAnswers} onCopy={copy} />
            <p role="status" className="help">
              {copied}
            </p>
          </section>
        </div>
      </div>
    </section>
  )
}
