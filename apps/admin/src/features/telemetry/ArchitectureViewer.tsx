import { useId, useRef, useState } from 'react'
import { Info, Maximize2, Minimize2, X } from 'lucide-react'
import architectureUrl from './architecture.png'

export function ArchitectureViewer() {
  const dialog = useRef<HTMLDialogElement>(null)
  const viewport = useRef<HTMLDivElement>(null)
  const titleId = useId()
  const [opened, setOpened] = useState(false)
  const [actualSize, setActualSize] = useState(false)

  function open() {
    setOpened(true)
    setActualSize(false)
    dialog.current?.showModal()
  }

  function toggleSize() {
    viewport.current?.scrollTo(0, 0)
    setActualSize(value => !value)
  }

  return <>
    <button type="button" className="telemetry-architecture-trigger" aria-haspopup="dialog" onClick={open}>
      <Info size={16} aria-hidden="true" /> Architecture
    </button>
    <dialog ref={dialog} className="telemetry-architecture-viewer" aria-labelledby={titleId}
      onClose={() => setOpened(false)}>
      <header>
        <h2 id={titleId}>Reference architecture</h2>
        <div>
          <button type="button" onClick={toggleSize} aria-pressed={actualSize}>
            {actualSize ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
            {actualSize ? 'Fit screen' : 'Actual size'}
          </button>
          <button type="button" aria-label="Close architecture" onClick={() => dialog.current?.close()}>
            <X size={19} aria-hidden="true" />
          </button>
        </div>
      </header>
      <div ref={viewport} tabIndex={0} role="region" aria-label="Architecture diagram"
        className={actualSize ? 'architecture-image actual-size' : 'architecture-image'}>
        {opened && <img src={architectureUrl} width={2688} height={1512}
          alt="Nivaran AI reference architecture from intake channels and edge protection through the API, queues, worker pools, data storage, governance and telemetry." />}
      </div>
    </dialog>
  </>
}
