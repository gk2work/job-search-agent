import { useRef, useState } from 'react'
import { readCv } from './api'
import Icon from './Icon'
import { asDay } from './JobParts'
import Problem from './Problem'

const MAX_BYTES = 5 * 1024 * 1024

export default function Upload({ options, signedIn, onRead, onSkip }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)
  const input = useRef(null)
  const { coverage, domains } = options

  async function read(file) {
    if (!file || busy) return
    setError('')
    if (file.size > MAX_BYTES) {
      setError('This file is larger than 5 MB. Please upload a smaller one.')
      return
    }
    setBusy(file.name)
    try {
      onRead(await readCv(file))
    } catch (e) {
      setError(e.message)
      setBusy('')
    }
  }

  return (
    <>
      <section className="hero">
        <div>
          <h1 tabIndex={-1}>Find chip design jobs that fit your CV</h1>
          <p className="lead">
            Upload your CV and see open VLSI jobs in India, ranked by how well they match your domain, skills and
            experience. Every match tells you why.
          </p>
          {coverage?.jobs > 0 && (
            <dl className="figures">
              <div>
                <dt>open jobs</dt>
                <dd>{coverage.jobs.toLocaleString('en-IN')}</dd>
              </div>
              <div>
                <dt>companies hiring</dt>
                <dd>{coverage.companies.length}</dd>
              </div>
              <div>
                <dt>chip domains</dt>
                <dd>{domains.length}</dd>
              </div>
            </dl>
          )}
        </div>

        <div className="card upload">
          <div
            className={over ? 'drop over' : 'drop'}
            onDragOver={(e) => {
              e.preventDefault()
              setOver(true)
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setOver(false)
              read(e.dataTransfer.files[0])
            }}
          >
            <Icon name="upload" />
            <input
              ref={input}
              id="cv"
              type="file"
              accept=".pdf,.docx"
              className="hidden"
              tabIndex={-1}
              aria-label="CV file"
              onChange={(e) => {
                read(e.target.files[0])
                e.target.value = ''
              }}
            />
            <button className="primary" disabled={Boolean(busy)} onClick={() => input.current.click()}>
              {busy ? 'Reading your CV…' : 'Choose your CV'}
            </button>
            <p>{busy || 'or drop it here. PDF or Word (.docx), up to 5 MB.'}</p>
          </div>
          <Problem>{error}</Problem>
          <p className="help">
            We read your CV once and don’t keep the file. Your profile is saved{' '}
            {signedIn ? 'in your account' : 'only in this browser'}.
          </p>
          <button className="link" onClick={onSkip} disabled={Boolean(busy)}>
            Fill in a profile without a CV
          </button>
        </div>
      </section>

      <section className="band">
        <h2>How it works</h2>
        <ol className="how">
          <li>
            <h3>Upload your CV</h3>
            <p>We suggest your domains, years and skills, and show the CV lines behind each one.</p>
          </li>
          <li>
            <h3>Check your profile</h3>
            <p>Correct anything that’s wrong. Matches come only from what you confirm.</p>
          </li>
          <li>
            <h3>Apply on the company’s site</h3>
            <p>Compare a job with your CV, draft a letter, then apply yourself. We never submit for you.</p>
          </li>
        </ol>
      </section>

      {coverage?.companies.length > 0 && (
        <section className="band">
          <h2>Companies with open jobs</h2>
          <ul className="tags">
            {coverage.companies.map((name) => (
              <li key={name} className="tag">
                {name}
              </li>
            ))}
          </ul>
          <p className="help">
            Read from each company’s own career site. Last checked {asDay(coverage.updated)}. We are not affiliated
            with these companies.
          </p>
        </section>
      )}
    </>
  )
}
