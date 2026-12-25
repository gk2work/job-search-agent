const PATHS = {
  upload: 'M12 16V4m0 0L7 9m5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3',
  external: 'M14 4h6v6m0-6-9 9M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5',
  bookmark: 'M6 4h12v16l-6-4-6 4z',
  check: 'm5 12 5 5 9-10',
  filter: 'M4 6h16M7 12h10M10 18h4',
  mail: 'M4 6h16v12H4zm0 0 8 7 8-7',
  edit: 'M4 20h4L19 9l-4-4L4 16z',
}

export default function Icon({ name }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}
