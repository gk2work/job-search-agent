export default function Privacy({ contact, accounts }) {
  return (
    <article className="card">
      <h1 tabIndex={-1}>Privacy</h1>
      <p className="lead">We keep as little as we can, and you can delete it yourself at any time.</p>

      <h2>Your CV</h2>
      <p>
        We read the file in memory to suggest a profile, then discard it. We don’t store it, write it to a log or
        send it to another company. The same goes when you match your CV to one job.
      </p>

      <h2>Preparing an application</h2>
      <p>
        Your cover letter is written in your browser and is not sent to us or saved. Your usual answers, such as
        notice period and salary, are saved only in your browser. They are removed when you{' '}
        {accounts && 'sign out, '}delete your profile, or press “Delete these answers”.
      </p>

      <h2>{accounts ? 'Without an account' : 'Your profile'}</h2>
      <p>
        Your profile (domains, years of experience, cities and skills) is saved only in your browser. It is sent to
        us each time you look at jobs, and we don’t keep it. “Delete my profile” removes it.
      </p>

      {accounts && (
        <>
          <h2>With an account</h2>
          <p>We keep these until you delete them:</p>
          <ul>
            <li>your email address, and when you joined</li>
            <li>your profile: domains, years of experience, cities and skills</li>
            <li>the jobs you track, with their status, dates and your notes</li>
            <li>whether you want job emails, and up to when we have sent them</li>
          </ul>
          <p>
            We use your email address only for sign-in codes and the job emails you ask for. The company that
            delivers our email sees your address and what those emails say.
          </p>
        </>
      )}

      <h2>Searching other job sites</h2>
      <p>
        We only link to LinkedIn, Google, Naukri and the others. When you open one of those links, that site gets
        the job title and place in the search, and sees your visit as it would any other. We don’t send it your CV
        or profile.
      </p>

      <h2>{accounts ? 'Where it is kept' : 'Where it is handled'}</h2>
      <p>
        {accounts
          ? 'This site runs on Vercel, and accounts are kept in a database run by Neon. Both work in Singapore, so your data is handled outside India. They process it for us.'
          : 'This site runs on Vercel, in Singapore, so your CV and profile are handled outside India while we answer you.'}
      </p>

      <h2>Cookies and visits</h2>
      <p>
        {accounts ? 'One cookie keeps you signed in for up to 30 days.' : 'We set no cookies.'} There is no
        advertising and no tracking of your visits. To stop abuse, we count requests from each internet address in
        memory and don’t write them down. Our hosting company sees each visit, as any host does, and may keep
        technical logs for a short time.
        {accounts && ' If you ask for a sign-in code but don’t use it, we clear that address after a day.'}
      </p>

      {accounts && (
        <>
          <h2>Your choices</h2>
          <p>
            In your account you can download everything we hold, turn off emails, or delete the account. Deleting
            removes all of it from our database at once. The database’s recovery history, which only we can use
            to undo a mistake, forgets it within a day.
          </p>
        </>
      )}
      {contact && (
        <p>
          For questions, corrections or complaints, write to <a href={`mailto:${contact}`}>{contact}</a>.
        </p>
      )}
    </article>
  )
}
