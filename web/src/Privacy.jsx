export default function Privacy({ contact }) {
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
        notice period and salary, are saved only in your browser. They are removed when you sign out, delete your
        profile, or press “Delete these answers”.
      </p>

      <h2>Without an account</h2>
      <p>
        Your profile (domains, years of experience, cities and skills) is saved only in your browser. It is sent to
        us each time you look at jobs, and we don’t keep it. “Delete my profile” removes it.
      </p>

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

      <h2>Where it is kept</h2>
      <p>
        This site runs on Vercel, and accounts are kept in a database run by Neon. Both work in Singapore, so
        your data is handled outside India. They process it for us.
      </p>

      <h2>Cookies and visits</h2>
      <p>
        One cookie keeps you signed in for up to 30 days. There is no advertising and no tracking of your
        visits. To stop abuse, we count requests from each internet address in memory and don’t write them down.
        Our hosting company sees each visit, as any host does, and may keep technical logs for a short time.
        If you ask for a sign-in code but don’t use it, we clear that address after a day.
      </p>

      <h2>Your choices</h2>
      <p>
        In your account you can download everything we hold, turn off emails, or delete the account. Deleting
        removes all of it from our database at once. The database’s recovery history, which only we can use to
        undo a mistake, forgets it within a day.
      </p>
      {contact && (
        <p>
          For questions, corrections or complaints, write to <a href={`mailto:${contact}`}>{contact}</a>.
        </p>
      )}
    </article>
  )
}
