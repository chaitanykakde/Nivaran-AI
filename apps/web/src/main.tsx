import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App'
import { I18nProvider } from './i18n/useI18n'
import { ThemeProvider } from './theme/useTheme'
import { TtsProvider } from './lib/useTts'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <I18nProvider>
        <TtsProvider>
          <App />
        </TtsProvider>
      </I18nProvider>
    </ThemeProvider>
  </StrictMode>,
)
