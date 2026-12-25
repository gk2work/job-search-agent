export default function Problem({ children }) {
  return children ? (
    <p className="message bad" role="alert">
      {children}
    </p>
  ) : null
}
