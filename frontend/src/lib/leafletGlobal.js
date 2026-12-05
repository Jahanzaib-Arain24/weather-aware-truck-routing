import L from 'leaflet'

if (typeof window !== 'undefined' && !window.L) {
  window.L = L
}

export default L
