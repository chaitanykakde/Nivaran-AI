/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string
  readonly VITE_DEMO_OFFICER_USER?: string
  readonly VITE_DEMO_OFFICER_PASS?: string
  readonly VITE_AUTO_LOGIN?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
