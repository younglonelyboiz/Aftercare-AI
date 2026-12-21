import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import AuthRoot from './components/Auth/AuthRoot.jsx'
import AppDialog from './components/Common/AppDialog.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <AuthRoot />
    <AppDialog />
  </StrictMode>,
)
