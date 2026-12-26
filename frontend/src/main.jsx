import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './theme/prefs' // applies saved appearance before React renders
import './styles/global.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
